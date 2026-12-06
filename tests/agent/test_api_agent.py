"""Tests del servicio web del agente (Fase 4, Parte A).

Verifica endpoints, códigos HTTP, validaciones y CORS usando
TestClient con dependencias inyectadas (FakeModel + API falsa).
"""

pytest = __import__("pytest")
pytest.importorskip("langgraph")

from io import BytesIO
from pathlib import Path

import httpx
import pytest as pt
from fastapi.testclient import TestClient

from agent.config import load_settings
from agent.incidents import IncidentStore
from agent.llm import FakeModel
from agent.main import create_app
from agent.schemas import Classification
from agent.state import Deps
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient
from tests.agent.conftest import FakeAPIConfig, _make_handler


# --- Helpers ------------------------------------------------------------------


def _build_app(tmp_path: Path, fake_api_config: FakeAPIConfig | None = None):
    """Crea una app de test con todas las dependencias en tmp_path."""
    settings = load_settings(
        vigia_api_url="http://localhost:8000",
        google_api_key="test-key",
        gemini_model="models/test",
        agent_data_dir=tmp_path / "agent_data",
        agent_log_dir=tmp_path / "logs",
    )
    if fake_api_config is None:
        fake_api_config = FakeAPIConfig()
    transport = httpx.MockTransport(_make_handler(fake_api_config))
    vigia = VigiaClient(settings, transport=transport)
    uploads = UploadStore(settings.agent_data_dir / "uploads")
    incidents = IncidentStore(settings.agent_data_dir / "incidents.db")

    # FakeModel con script para analizar: classify → analyze + mode
    llm = FakeModel()

    deps = Deps(
        settings=settings,
        vigia=vigia,
        uploads=uploads,
        incidents=incidents,
        llm=llm,
    )
    application = create_app(settings=settings, deps=deps)
    return TestClient(application), deps, fake_api_config, llm


# --- Validaciones de /agente/mensaje -----------------------------------------


class TestMensajeValidation:
    """Validaciones de entrada del endpoint POST /agente/mensaje."""

    def test_texto_vacio_400(self, tmp_path: Path) -> None:
        """Texto vacío devuelve 400."""
        client, *_ = _build_app(tmp_path)
        resp = client.post("/agente/mensaje", data={"text": ""})
        assert resp.status_code == 400
        assert "vacío" in resp.json()["detail"].lower()

    def test_texto_largo_400(self, tmp_path: Path) -> None:
        """Texto > 1000 caracteres devuelve 400."""
        client, *_ = _build_app(tmp_path)
        resp = client.post("/agente/mensaje", data={"text": "a" * 1001})
        assert resp.status_code == 400
        assert "1000" in resp.json()["detail"]

    def test_thread_id_invalido_400(self, tmp_path: Path) -> None:
        """thread_id que no es 32 hex devuelve 400."""
        client, *_ = _build_app(tmp_path)
        resp = client.post(
            "/agente/mensaje",
            data={"text": "hola", "thread_id": "not-valid-hex"},
        )
        assert resp.status_code == 400
        assert "hexadecimal" in resp.json()["detail"].lower()

    def test_extension_invalida_400(self, tmp_path: Path) -> None:
        """Video .webm devuelve 400."""
        client, *_ = _build_app(tmp_path)
        video = BytesIO(b"\x00" * 100)
        resp = client.post(
            "/agente/mensaje",
            data={"text": "revisa esto"},
            files={"video": ("clip.webm", video, "video/webm")},
        )
        assert resp.status_code == 400
        assert ".webm" in resp.json()["detail"]


# --- 409: pausa pendiente ----------------------------------------------------


class TestPausaConflict:
    """409 cuando el hilo tiene un borrador esperando decisión."""

    def test_mensaje_con_pausa_409(self, tmp_path: Path) -> None:
        """Enviar mensaje en un hilo pausado devuelve 409."""
        client, deps, config, llm = _build_app(tmp_path)

        # Provocar una pausa: enviar video con análisis suspicious
        llm._script = [
            Classification(
                intent="analyze", mode="peleas",
                reason="test: forzar analyze",
            ),
        ]
        video = BytesIO(b"\x00" * 512)
        resp = client.post(
            "/agente/mensaje",
            data={"text": "revisa peleas", "thread_id": "a" * 32},
            files={"video": ("test.mp4", video, "video/mp4")},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["kind"] == "approval_required"

        # Segundo mensaje al mismo hilo → 409
        resp2 = client.post(
            "/agente/mensaje",
            data={"text": "otro mensaje", "thread_id": "a" * 32},
        )
        assert resp2.status_code == 409

    def test_decision_sin_pausa_409(self, tmp_path: Path) -> None:
        """Decisión en un hilo sin pausa devuelve 409."""
        client, *_ = _build_app(tmp_path)
        resp = client.post(
            "/agente/decision",
            json={
                "thread_id": "b" * 32,
                "decision": "approve",
            },
        )
        assert resp.status_code == 409


# --- Validaciones de /agente/decision ----------------------------------------


class TestDecisionValidation:
    """Validaciones de la decisión humana."""

    def test_correct_sin_label_400(self, tmp_path: Path) -> None:
        """Decisión 'correct' sin label devuelve 400."""
        client, deps, config, llm = _build_app(tmp_path)

        # Crear pausa primero
        llm._script = [
            Classification(
                intent="analyze", mode="peleas",
                reason="test",
            ),
        ]
        video = BytesIO(b"\x00" * 512)
        client.post(
            "/agente/mensaje",
            data={"text": "revisa peleas", "thread_id": "c" * 32},
            files={"video": ("test.mp4", video, "video/mp4")},
        )

        # Decidir sin label
        resp = client.post(
            "/agente/decision",
            json={
                "thread_id": "c" * 32,
                "decision": "correct",
                # sin label
            },
        )
        assert resp.status_code == 400


# --- Flujo feliz completo ---------------------------------------------------


class TestFlujoFeliz:
    """Flujo completo: mensaje → approval → decisión → incident_id."""

    def test_analisis_aprobacion_registro(self, tmp_path: Path) -> None:
        """Video suspicious → approval_required → approve → incident_id."""
        client, deps, config, llm = _build_app(tmp_path)
        tid = "d" * 32

        # 1. Enviar video
        llm._script = [
            Classification(
                intent="analyze", mode="peleas",
                reason="test: flujo feliz",
            ),
        ]
        video = BytesIO(b"\x00" * 512)
        resp = client.post(
            "/agente/mensaje",
            data={"text": "revisa este video de peleas", "thread_id": tid},
            files={"video": ("fight.mp4", video, "video/mp4")},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["kind"] == "approval_required"
        assert body["draft"] is not None
        assert body["thread_id"] == tid

        # 2. Verificar /agente/pendiente
        resp_pend = client.get(f"/agente/pendiente?thread_id={tid}")
        assert resp_pend.status_code == 200
        pend = resp_pend.json()
        assert pend["paused"] is True
        assert pend["draft"] is not None

        # 3. Aprobar
        resp_dec = client.post(
            "/agente/decision",
            json={
                "thread_id": tid,
                "decision": "approve",
            },
        )
        assert resp_dec.status_code == 200
        dec_body = resp_dec.json()
        assert dec_body["kind"] == "answer"
        assert dec_body["incident_id"] is not None

        # 4. Verificar que ya no hay pausa
        resp_pend2 = client.get(f"/agente/pendiente?thread_id={tid}")
        pend2 = resp_pend2.json()
        assert pend2["paused"] is False


# --- /agente/pendiente -------------------------------------------------------


class TestPendiente:
    """El endpoint /agente/pendiente devuelve borrador durante la pausa."""

    def test_sin_pausa_paused_false(self, tmp_path: Path) -> None:
        """Sin pausa devuelve paused=false y draft=null."""
        client, *_ = _build_app(tmp_path)
        resp = client.get(f"/agente/pendiente?thread_id={'e' * 32}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["paused"] is False
        assert body["draft"] is None


# --- CORS --------------------------------------------------------------------


class TestCORS:
    """Verifica que CORS esté configurado para localhost:5173."""

    def test_cors_presente(self, tmp_path: Path) -> None:
        """La respuesta incluye el header Access-Control-Allow-Origin."""
        client, *_ = _build_app(tmp_path)
        resp = client.options(
            "/agente/salud",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


# --- /agente/salud -----------------------------------------------------------


class TestSalud:
    """Verifica el endpoint de salud del agente."""

    def test_salud_responde(self, tmp_path: Path) -> None:
        """/agente/salud devuelve agent=ok y estado de la API."""
        client, *_ = _build_app(tmp_path)
        resp = client.get("/agente/salud")
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent"] == "ok"
        assert "llm_configured" in body
        assert "vigia_api" in body
        assert body["vigia_api"]["reachable"] is True
