"""Fixtures compartidas para los tests del agente.

Incluye una API falsa con httpx.MockTransport, settings temporales
y un AgentContext listo para usar.

Requisito: .venv-agente con langgraph instalado (§ Fase 1).
"""

pytest = __import__("pytest")
pytest.importorskip("langgraph")

import json
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest as pt

from agent.config import Settings, load_settings
from agent.incidents import IncidentStore
from agent.run_log import RunLog
from agent.state import AgentContext, Deps
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient


# --- Respuestas de la API falsa --------------------------------------------

_HEALTH_OK: dict[str, Any] = {
    "status": "ok",
    "model_loaded": True,
    "device": "cpu",
    "model": "mobilenet_lstm",
}

_MODES: list[dict[str, Any]] = [
    {
        "id": "peleas",
        "label": "Peleas · RWF-2000",
        "available": True,
        "detail": "Disponible",
        "reason": "Patrón visual similar a clips Fight de RWF-2000; requiere revisión humana.",
        "metrics": "mobilenet_lstm",
    },
    {
        "id": "interior",
        "label": "Riesgo observable en interiores · ASHEN",
        "available": True,
        "detail": "Disponible",
        "reason": "Similitud con clips Riesgo de ASHEN.",
        "metrics": "interior",
    },
    {
        "id": "exterior",
        "label": "Riesgo observable en exteriores · ASHEN",
        "available": False,
        "detail": "Falta el checkpoint entrenado.",
        "reason": "Evaluación exterior no concluyente.",
        "metrics": None,
    },
]

_METRICS_PELEAS: dict[str, Any] = {
    "model": "mobilenet_lstm",
    "final": {
        "accuracy": 0.73,
        "f1_macro": 0.72,
        "recall_per_class": {"Fight": 0.62, "Normal": 0.84},
        "confusion_matrix": [[168, 32], [76, 124]],
    },
}

_METRICS_INTERIOR: dict[str, Any] = {
    "model": "interior",
    "mode": "interior",
    "final": {
        "accuracy": 0.758,
        "f1_macro": 0.75,
        "recall_per_class": {"Riesgo": 0.70, "Normal": 0.82},
        "confusion_matrix": [[10, 3], [5, 11]],
    },
}

_PREDICT_SUSPICIOUS: dict[str, Any] = {
    "verdict": "suspicious",
    "confidence": 0.81,
    "timeline": [
        {"start": 0.0, "end": 2.0, "score": 0.3},
        {"start": 2.0, "end": 4.0, "score": 0.75},
        {"start": 4.0, "end": 6.0, "score": 0.81},
        {"start": 6.0, "end": 8.0, "score": 0.78},
        {"start": 8.0, "end": 10.0, "score": 0.4},
    ],
    "video_duration": 10.0,
    "video_id": "test_video_001",
    "threshold": 0.5,
    "model": "mobilenet_lstm",
    "mode": "peleas",
    "reason": "Patrón visual similar a clips Fight de RWF-2000; requiere revisión humana.",
    "segment_seconds": 2.0,
    "default_threshold": 0.5,
    "segments": [
        {"start": 0.0, "end": 2.0, "score": 0.3},
        {"start": 2.0, "end": 4.0, "score": 0.75},
        {"start": 4.0, "end": 6.0, "score": 0.81},
        {"start": 6.0, "end": 8.0, "score": 0.78},
        {"start": 8.0, "end": 10.0, "score": 0.4},
    ],
    "video": {"name": "test.mp4", "duration_s": 10.0},
    "clip_url": None,
}

_PREDICT_NORMAL: dict[str, Any] = {
    **_PREDICT_SUSPICIOUS,
    "verdict": "normal",
    "confidence": 0.3,
    "timeline": [
        {"start": 0.0, "end": 2.0, "score": 0.1},
        {"start": 2.0, "end": 4.0, "score": 0.2},
    ],
    "segments": [
        {"start": 0.0, "end": 2.0, "score": 0.1},
        {"start": 2.0, "end": 4.0, "score": 0.2},
    ],
}


class FakeAPIConfig:
    """Permite forzar errores en la API falsa desde los tests."""

    def __init__(self) -> None:
        self.force_status: int | None = None
        self.force_connect_error: bool = False
        self.force_timeout: bool = False
        self.predict_response: dict[str, Any] = _PREDICT_SUSPICIOUS


def _make_handler(config: FakeAPIConfig):
    """Crea un handler para MockTransport que simula la API de Vigía."""

    def handler(request: httpx.Request) -> httpx.Response:
        # Simular errores de conexión y timeout
        if config.force_connect_error:
            raise httpx.ConnectError("Connection refused")
        if config.force_timeout:
            raise httpx.ReadTimeout("Read timed out")

        path = request.url.path

        # Forzar un código HTTP específico
        if config.force_status is not None:
            status = config.force_status
            config.force_status = None
            if status == 400:
                return httpx.Response(400, json={"detail": "Video inválido."})
            if status == 413:
                return httpx.Response(413, json={"detail": "Video demasiado grande."})
            if status == 503:
                return httpx.Response(
                    503, json={"detail": "Modelo no disponible: Peleas."}
                )
            return httpx.Response(status, json={"detail": "Error interno."})

        if path == "/health":
            return httpx.Response(200, json=_HEALTH_OK)
        if path == "/modes":
            return httpx.Response(200, json=_MODES)
        if path == "/metrics":
            model = dict(request.url.params).get("model", "")
            if model == "mobilenet_lstm" or model == "peleas":
                return httpx.Response(200, json=_METRICS_PELEAS)
            if model == "interior":
                return httpx.Response(200, json=_METRICS_INTERIOR)
            return httpx.Response(400, json={"detail": "Modelo desconocido."})
        if path == "/predict":
            return httpx.Response(200, json=config.predict_response)

        return httpx.Response(404, json={"detail": "Not found"})

    return handler


@pt.fixture
def fake_api_config() -> FakeAPIConfig:
    """Configuración de la API falsa, ajustable por cada test."""
    return FakeAPIConfig()


@pt.fixture
def fake_api(fake_api_config: FakeAPIConfig) -> httpx.MockTransport:
    """MockTransport que responde como la API real."""
    return httpx.MockTransport(_make_handler(fake_api_config))


@pt.fixture
def tmp_settings(tmp_path: Path) -> Settings:
    """Settings apuntando a carpetas temporales."""
    return load_settings(
        vigia_api_url="http://localhost:8000",
        google_api_key="test-key-not-real",
        gemini_model="models/test-model",
        agent_data_dir=tmp_path / "agent_data",
        agent_log_dir=tmp_path / "logs",
        max_tool_calls=4,
    )


@pt.fixture
def tmp_uploads(tmp_settings: Settings) -> UploadStore:
    """UploadStore en directorio temporal."""
    uploads_dir = tmp_settings.agent_data_dir / "uploads"
    return UploadStore(uploads_dir)


@pt.fixture
def tmp_incidents(tmp_settings: Settings) -> IncidentStore:
    """IncidentStore con base de datos temporal."""
    db_path = tmp_settings.agent_data_dir / "incidents.db"
    store = IncidentStore(db_path)
    yield store
    store.close()


@pt.fixture
def tmp_run_log(tmp_settings: Settings) -> RunLog:
    """RunLog en directorio temporal."""
    log = RunLog(tmp_settings.agent_log_dir, thread_id="test_thread", kind="message")
    yield log
    log.close()


@pt.fixture
def agent_ctx(
    tmp_settings: Settings,
    fake_api: httpx.MockTransport,
    tmp_uploads: UploadStore,
    tmp_incidents: IncidentStore,
    tmp_run_log: RunLog,
) -> AgentContext:
    """AgentContext completo con dependencias falsas, listo para tests."""
    vigia = VigiaClient(tmp_settings, transport=fake_api)
    deps = Deps(
        settings=tmp_settings,
        vigia=vigia,
        uploads=tmp_uploads,
        incidents=tmp_incidents,
    )
    return AgentContext(deps=deps, log=tmp_run_log)


def make_test_video(name: str = "test.mp4", size: int = 1024) -> tuple[str, BytesIO]:
    """Crea un stream de video falso para tests de uploads."""
    return name, BytesIO(b"\x00" * size)
