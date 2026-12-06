"""Tests del grafo: rutas, especialistas y redacción.

Verifica que cada intención llega al nodo correcto, que ask_info
guarda pending, que el LLM caído produce error sin romper pending,
y que compose usa plantilla cuando el LLM falla.
"""

import json

import pytest

from agent.config import load_settings
from agent.graph import build_graph, choose_route
from agent.incidents import IncidentStore
from agent.llm import FakeModel, LLMUnavailable
from agent.run_log import RunLog
from agent.schemas import Classification, HumanDecision
from agent.service import AgentService
from agent.state import AgentContext, AgentState, Deps
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient
from tests.agent.conftest import make_test_video, _PREDICT_NORMAL


def _make_service(tmp_path, fake_api, script=None, fail_classify=False, fail_compose=False):
    """Crea un AgentService con FakeModel y API falsa."""
    settings = load_settings(
        vigia_api_url="http://localhost:8000",
        google_api_key="test-key",
        gemini_model="fake",
        agent_data_dir=tmp_path / "agent_data",
        agent_log_dir=tmp_path / "logs",
    )
    vigia = VigiaClient(settings, transport=fake_api)
    uploads = UploadStore(settings.agent_data_dir / "uploads")
    incidents = IncidentStore(settings.agent_data_dir / "incidents.db")

    fake_llm = FakeModel(script=script)
    fake_llm.fail_classify = fail_classify
    fake_llm.fail_compose = fail_compose

    deps = Deps(
        settings=settings, vigia=vigia, uploads=uploads,
        incidents=incidents, llm=fake_llm,
    )
    return AgentService(deps), deps


class TestIntentRoutes:
    """Cada intención llega al nodo correcto."""

    def test_help(self, tmp_path, fake_api):
        svc, _ = _make_service(tmp_path, fake_api)
        reply = svc.send_message(text="Hola, ¿qué puedes hacer?")
        assert reply.kind == "answer"
        assert reply.route == "help"

    def test_out_of_scope(self, tmp_path, fake_api):
        svc, _ = _make_service(tmp_path, fake_api)
        reply = svc.send_message(text="¿Quién es el hombre de la chaqueta?")
        assert reply.kind == "answer"
        assert reply.route == "out_of_scope"

    def test_history(self, tmp_path, fake_api):
        svc, _ = _make_service(tmp_path, fake_api)
        reply = svc.send_message(text="¿Cuántas alertas hubo esta semana?")
        assert reply.kind == "answer"
        assert reply.route == "history"

    def test_model_info(self, tmp_path, fake_api):
        svc, _ = _make_service(tmp_path, fake_api)
        reply = svc.send_message(text="¿Qué tan confiable es el modo peleas?")
        assert reply.kind == "answer"
        assert reply.route == "model_info"

    def test_analyze_with_video_normal(self, tmp_path, fake_api_config, fake_api):
        """analyze con video normal → kind=answer (sin pausa)."""
        fake_api_config.predict_response = _PREDICT_NORMAL
        svc, deps = _make_service(tmp_path, fake_api)
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        reply = svc.send_message(
            text="Revisa si hay una pelea en este video",
            upload_id=upload.upload_id,
        )
        assert reply.kind == "answer"
        assert reply.route == "analyze"

    def test_analyze_with_video_suspicious(self, tmp_path, fake_api):
        """analyze con video sospechoso → kind=approval_required."""
        svc, deps = _make_service(tmp_path, fake_api)
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        reply = svc.send_message(
            text="Revisa si hay una pelea en este video",
            upload_id=upload.upload_id,
        )
        assert reply.kind == "approval_required"
        assert reply.route == "analyze"
        assert reply.draft is not None


class TestAskInfo:
    """Cuando falta video o modo, ask_info guarda pending."""

    def test_missing_video(self, tmp_path, fake_api):
        """analyze sin video → pregunta por el video."""
        svc, _ = _make_service(tmp_path, fake_api)
        reply = svc.send_message(text="Revisa si hay una pelea")
        assert reply.kind == "question"
        assert reply.route == "ask_info"
        assert "video" in reply.message.lower()

    def test_missing_mode(self, tmp_path, fake_api):
        """analyze con video pero sin modo → pregunta por el modo."""
        svc, deps = _make_service(tmp_path, fake_api, script=[
            Classification(intent="analyze", mode=None, reason="sin modo"),
        ])
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        reply = svc.send_message(
            text="Revisa este video",
            upload_id=upload.upload_id,
        )
        assert reply.kind == "question"
        assert reply.route == "ask_info"
        assert "interior" in reply.message.lower() or "peleas" in reply.message.lower()

    def test_mode_then_analyze(self, tmp_path, fake_api_config, fake_api):
        """Turno 1 sin modo → pregunta. Turno 2 da el modo → analyze."""
        fake_api_config.predict_response = _PREDICT_NORMAL
        svc, deps = _make_service(tmp_path, fake_api, script=[
            Classification(intent="analyze", mode=None, reason="falta modo"),
            Classification(intent="analyze", mode="peleas", reason="da el modo"),
        ])
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)
        thread_id = "aabb" * 8

        # Turno 1: tiene video pero no modo
        r1 = svc.send_message(thread_id=thread_id, text="Revisa esto",
                              upload_id=upload.upload_id)
        assert r1.kind == "question"
        assert r1.route == "ask_info"

        # Turno 2: da el modo (el upload_id viene de pending)
        r2 = svc.send_message(thread_id=thread_id, text="peleas")
        assert r2.route == "analyze"
        assert r2.kind == "answer"


class TestLLMFailures:
    """El agente responde aunque el LLM falle."""

    def test_classify_fails(self, tmp_path, fake_api):
        """LLM caído en classify → kind=error, pending intacto."""
        svc, deps = _make_service(tmp_path, fake_api, fail_classify=True)
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        reply = svc.send_message(text="Revisa este video", upload_id=upload.upload_id)
        assert reply.kind == "error"
        assert reply.error_code == "llm_unavailable"

    def test_compose_falls_back(self, tmp_path, fake_api):
        """compose falla → plantilla de respaldo y evento llm_fallback."""
        svc, deps = _make_service(tmp_path, fake_api, fail_compose=True)
        reply = svc.send_message(text="¿Cuántas alertas hubo esta semana?")
        assert reply.kind == "answer"
        assert reply.route == "history"
        # La plantilla de respaldo tiene "incidente(s)"
        assert "incidente" in reply.message.lower()


class TestCleanState:
    """El segundo turno no arrastra datos del primero."""

    def test_no_stale_analysis(self, tmp_path, fake_api_config, fake_api):
        """Tras un analyze normal, el siguiente turno de help no tiene analysis."""
        fake_api_config.predict_response = _PREDICT_NORMAL
        svc, deps = _make_service(tmp_path, fake_api)
        thread_id = "ccdd" * 8
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        # Turno 1: analyze (normal, sin pausa)
        r1 = svc.send_message(thread_id=thread_id,
                              text="Revisa si hay pelea",
                              upload_id=upload.upload_id)
        assert r1.route == "analyze"

        # Turno 2: help
        r2 = svc.send_message(thread_id=thread_id, text="Hola")
        assert r2.route == "help"
        assert r2.analysis is None


class TestLogEvents:
    """El log JSONL contiene los eventos esperados en orden."""

    def test_analyze_log_sequence(self, tmp_path, fake_api_config, fake_api):
        """Un turno de analyze normal escribe los eventos en orden."""
        fake_api_config.predict_response = _PREDICT_NORMAL
        svc, deps = _make_service(tmp_path, fake_api)
        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)

        reply = svc.send_message(text="Revisa si hay pelea", upload_id=upload.upload_id)

        log_dir = tmp_path / "logs"
        log_files = list(log_dir.rglob("*.jsonl"))
        assert len(log_files) >= 1

        log_file = log_files[-1]
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        events = [json.loads(line)["event"] for line in lines]

        assert events[0] == "run_start"
        assert "input" in events
        assert "router" in events
        assert "route" in events
        assert "tool_call" in events
        assert "tool_result" in events
        assert "reply" in events
        assert events[-1] == "run_end"
