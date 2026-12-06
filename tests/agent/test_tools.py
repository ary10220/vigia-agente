"""Tests de las herramientas del agente.

Verifica cada herramienta, la lista blanca, el límite de llamadas
y la función flagged_segments.
"""

from io import BytesIO

import pytest

from agent.tools import (
    ROUTE_TOOLS,
    ToolResult,
    analyze_video,
    flagged_segments,
    get_model_info,
    notify_supervisor,
    query_incidents,
    register_incident,
    run_tool,
)
from tests.agent.conftest import FakeAPIConfig, make_test_video


class TestFlaggedSegments:
    """Agrupa tramos consecutivos con score >= threshold."""

    def test_segments_contiguos(self):
        """Tres tramos seguidos sobre el umbral se unen en uno."""
        timeline = [
            {"start": 0.0, "end": 2.0, "score": 0.3},
            {"start": 2.0, "end": 4.0, "score": 0.7},
            {"start": 4.0, "end": 6.0, "score": 0.8},
            {"start": 6.0, "end": 8.0, "score": 0.6},
            {"start": 8.0, "end": 10.0, "score": 0.2},
        ]
        result = flagged_segments(timeline, 0.5)
        assert len(result) == 1
        assert result[0]["start"] == 2.0
        assert result[0]["end"] == 8.0
        assert result[0]["max_score"] == 0.8

    def test_sin_flagged(self):
        """Ningún tramo supera el umbral."""
        timeline = [
            {"start": 0.0, "end": 2.0, "score": 0.1},
            {"start": 2.0, "end": 4.0, "score": 0.2},
        ]
        assert flagged_segments(timeline, 0.5) == []

    def test_dos_segmentos_separados(self):
        """Dos grupos separados por un tramo bajo."""
        timeline = [
            {"start": 0.0, "end": 2.0, "score": 0.7},
            {"start": 2.0, "end": 4.0, "score": 0.1},
            {"start": 4.0, "end": 6.0, "score": 0.9},
        ]
        result = flagged_segments(timeline, 0.5)
        assert len(result) == 2


class TestAnalyzeVideo:
    """analyze_video con distintos escenarios."""

    def test_suspicious(self, agent_ctx, tmp_uploads):
        """Video sospechoso devuelve verdict, flagged_segments y borra el archivo."""
        name, stream = make_test_video()
        upload = tmp_uploads.save(name, stream)

        result = analyze_video(agent_ctx, upload_id=upload.upload_id, mode="peleas")

        assert result.ok is True
        assert result.data["verdict"] == "suspicious"
        assert len(result.data["flagged_segments"]) > 0
        # El video se borró después del análisis exitoso (D12)
        assert tmp_uploads.get(upload.upload_id) is None

    def test_upload_not_found(self, agent_ctx):
        """upload_id inexistente devuelve error."""
        result = analyze_video(agent_ctx, upload_id="u_000000000000", mode="peleas")
        assert result.ok is False
        assert result.error.code == "upload_not_found"

    def test_invalid_mode(self, agent_ctx, tmp_uploads):
        """Modo inválido devuelve error sin llamar a la API."""
        name, stream = make_test_video()
        upload = tmp_uploads.save(name, stream)
        result = analyze_video(agent_ctx, upload_id=upload.upload_id, mode="invalido")
        assert result.ok is False
        assert result.error.code == "invalid_input"

    def test_invalid_threshold(self, agent_ctx, tmp_uploads):
        """Umbral fuera de rango devuelve error."""
        name, stream = make_test_video()
        upload = tmp_uploads.save(name, stream)
        result = analyze_video(
            agent_ctx, upload_id=upload.upload_id, mode="peleas", threshold=1.5
        )
        assert result.ok is False
        assert result.error.code == "invalid_input"

    def test_api_down_preserves_video(self, agent_ctx, tmp_uploads, fake_api_config):
        """Si la API no responde, el video se conserva para reintentar."""
        name, stream = make_test_video()
        upload = tmp_uploads.save(name, stream)
        fake_api_config.force_connect_error = True

        result = analyze_video(agent_ctx, upload_id=upload.upload_id, mode="peleas")

        assert result.ok is False
        assert result.error.code == "api_down"
        # El video NO se borró
        assert tmp_uploads.get(upload.upload_id) is not None


class TestGetModelInfo:
    """get_model_info con modos disponibles y no disponibles."""

    def test_all_modes(self, agent_ctx):
        """Devuelve info de los 3 modos."""
        result = get_model_info(agent_ctx)
        assert result.ok is True
        modes = result.data["modes"]
        assert len(modes) == 3

    def test_inconclusive_flag(self, agent_ctx):
        """Interior tiene < 30 clips de test, se marca inconcluyente."""
        result = get_model_info(agent_ctx, mode="interior")
        assert result.ok is True
        mode = result.data["modes"][0]
        assert mode["inconclusive"] is True
        # No debe exponer exactitud si es inconcluyente
        assert "accuracy" not in mode

    def test_conclusive_mode(self, agent_ctx):
        """Peleas tiene 400 clips de test, es concluyente."""
        result = get_model_info(agent_ctx, mode="peleas")
        assert result.ok is True
        mode = result.data["modes"][0]
        assert mode["inconclusive"] is False
        assert "accuracy" in mode


class TestQueryIncidents:
    """query_incidents con bitácora vacía y con datos."""

    def test_empty(self, agent_ctx):
        """Sin incidentes devuelve conteos en cero."""
        result = query_incidents(agent_ctx, period="week")
        assert result.ok is True
        assert result.data["total"] == 0

    def test_with_incident(self, agent_ctx):
        """Con un incidente registrado, el conteo es 1."""
        agent_ctx.deps.incidents.add_incident(
            thread_id="t1", run_id="r1", camera="caja",
            mode="peleas", video_name="v.mp4",
            model_verdict="suspicious", confidence=0.8,
            threshold=0.5, flagged_segments=[{"start": 0, "end": 2, "max_score": 0.8}],
            label="confirmed", decision="approve", summary="Test",
        )
        result = query_incidents(agent_ctx, period="all")
        assert result.data["total"] == 1
        assert result.data["by_label"]["confirmed"] == 1


class TestRegisterIncident:
    """register_incident inserta en la bitácora."""

    def test_register(self, agent_ctx):
        """Registra un incidente y devuelve incident_id."""
        draft = {
            "camera": "entrada",
            "mode": "peleas",
            "video_name": "clip.mp4",
            "verdict": "suspicious",
            "confidence": 0.81,
            "threshold": 0.5,
            "flagged_segments": [{"start": 2, "end": 6, "max_score": 0.81}],
            "summary": "Tramos sospechosos entre 2s y 6s.",
        }
        decision = {"decision": "approve", "notify": False}
        result = register_incident(
            agent_ctx,
            draft=draft,
            decision=decision,
            thread_id="t1",
            run_id="r1",
        )
        assert result.ok is True
        assert result.data["incident_id"] >= 1


class TestNotifySupervisor:
    """notify_supervisor inserta notificación simulada."""

    def test_notify(self, agent_ctx):
        """Notificación simulada devuelve notification_id."""
        # Primero registrar un incidente
        inc_id = agent_ctx.deps.incidents.add_incident(
            thread_id="t1", run_id="r1", camera=None,
            mode="peleas", video_name="v.mp4",
            model_verdict="suspicious", confidence=0.8,
            threshold=0.5, flagged_segments=[],
            label="confirmed", decision="approve", summary="Test",
        )
        result = notify_supervisor(agent_ctx, incident_id=inc_id)
        assert result.ok is True
        assert result.data["notification_id"] >= 1


class TestRunTool:
    """run_tool valida permisos y cuenta llamadas."""

    def test_whitelist_allowed(self, agent_ctx, tmp_uploads):
        """Herramienta permitida en su ruta se ejecuta."""
        name, stream = make_test_video()
        upload = tmp_uploads.save(name, stream)
        result = run_tool(
            agent_ctx, "analyze", "analyze_video",
            upload_id=upload.upload_id, mode="peleas",
        )
        assert result.ok is True
        assert agent_ctx.tool_calls == 1

    def test_whitelist_rejected(self, agent_ctx):
        """Herramienta fuera de su ruta se rechaza."""
        result = run_tool(agent_ctx, "history", "analyze_video", upload_id="x", mode="peleas")
        assert result.ok is False
        assert result.error.code == "tool_not_allowed"
        # No suma al contador
        assert agent_ctx.tool_calls == 0

    def test_limit_reached(self, agent_ctx):
        """Al llegar al límite, se rechaza la siguiente llamada."""
        agent_ctx.tool_calls = agent_ctx.deps.settings.max_tool_calls
        result = run_tool(agent_ctx, "history", "query_incidents", period="all")
        assert result.ok is False
        assert result.error.code == "tool_limit"

    def test_log_events(self, agent_ctx, tmp_run_log):
        """run_tool escribe tool_call y tool_result en el log."""
        result = run_tool(agent_ctx, "history", "query_incidents", period="all")
        assert result.ok is True

        # Leer el log y verificar los eventos
        tmp_run_log.close()
        import json
        lines = tmp_run_log.path.read_text(encoding="utf-8").strip().split("\n")
        events = [json.loads(line)["event"] for line in lines]
        assert "tool_call" in events
        assert "tool_result" in events
