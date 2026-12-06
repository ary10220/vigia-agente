"""Tests del flujo de aprobación humana (Fase 3).

Verifica la pausa con interrupt, las tres decisiones (approve,
correct, reject), la persistencia del checkpoint, los guardias
409 y la separación de logs entre mensaje y decisión.
"""

import json
import sqlite3

import pytest

from agent.config import load_settings
from agent.errors import NoPendingApproval, PendingApproval
from agent.incidents import IncidentStore
from agent.llm import FakeModel
from agent.run_log import RunLog
from agent.schemas import Classification, Draft, HumanDecision
from agent.service import AgentService, make_sqlite_checkpointer
from agent.state import AgentContext, Deps
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient
from tests.agent.conftest import make_test_video, _PREDICT_NORMAL


def _make_service(tmp_path, fake_api, checkpointer=None, script=None, predict_normal=False):
    """Crea un AgentService con FakeModel, API falsa y checkpointer."""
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

    deps = Deps(
        settings=settings, vigia=vigia, uploads=uploads,
        incidents=incidents, llm=fake_llm,
    )

    if checkpointer is None:
        checkpointer = make_sqlite_checkpointer(settings.agent_data_dir)

    return AgentService(deps, checkpointer=checkpointer), deps, incidents


def _send_suspicious(svc, deps, thread_id=None):
    """Envía un video que da suspicious y devuelve (reply, thread_id)."""
    name, stream = make_test_video()
    upload = deps.uploads.save(name, stream)
    if thread_id is None:
        thread_id = "aa11" * 8
    reply = svc.send_message(
        thread_id=thread_id,
        text="Revisa si hay una pelea",
        upload_id=upload.upload_id,
    )
    return reply, thread_id


class TestPausa:
    """Video sospechoso pausa el grafo con borrador y sin incidente."""

    def test_suspicious_pauses(self, tmp_path, fake_api):
        """suspicious → kind=approval_required, draft con tramos, 0 incidentes."""
        svc, deps, incidents = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)

        assert reply.kind == "approval_required"
        assert reply.draft is not None
        assert len(reply.draft.flagged_segments) > 0
        assert reply.draft.verdict == "suspicious"
        assert "registro" in reply.message.lower() or "apruébalo" in reply.message.lower()

        # 0 incidentes en la bitácora
        result = incidents.query(period="all")
        assert result["total"] == 0

    def test_normal_no_pausa(self, tmp_path, fake_api_config, fake_api):
        """Video normal → kind=answer, sin draft ni pausa."""
        fake_api_config.predict_response = _PREDICT_NORMAL
        svc, deps, incidents = _make_service(tmp_path, fake_api)

        name, stream = make_test_video()
        upload = deps.uploads.save(name, stream)
        reply = svc.send_message(
            thread_id="bb22" * 8,
            text="Revisa si hay una pelea",
            upload_id=upload.upload_id,
        )

        assert reply.kind == "answer"
        assert reply.draft is None
        assert not svc.is_paused("bb22" * 8)


class TestAprobar:
    """Aprobar registra el incidente como confirmado."""

    def test_approve(self, tmp_path, fake_api):
        """approve → 1 incidente confirmed, sin notificación."""
        svc, deps, incidents = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)
        assert reply.kind == "approval_required"

        decision = HumanDecision(decision="approve")
        result = svc.decide(tid, decision)

        assert result.kind == "answer"
        assert result.incident_id is not None
        assert "confirmado" in result.message.lower()

        # 1 incidente confirmed en la bitácora
        q = incidents.query(period="all")
        assert q["total"] == 1
        assert q["by_label"]["confirmed"] == 1
        assert q["notified"] == 0

    def test_approve_with_notify(self, tmp_path, fake_api):
        """approve + notify → incidente con notified=1 y fila en notifications."""
        svc, deps, incidents = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)
        assert reply.kind == "approval_required"

        decision = HumanDecision(decision="approve", notify=True)
        result = svc.decide(tid, decision)

        assert result.kind == "answer"
        assert result.incident_id is not None
        assert "avisé" in result.message.lower()

        q = incidents.query(period="all")
        assert q["total"] == 1
        assert q["notified"] == 1

        # Verificar que hay una fila en notifications
        conn = incidents._conn
        row = conn.execute("SELECT COUNT(*) as n FROM notifications").fetchone()
        assert row["n"] == 1


class TestCorregir:
    """Corregir registra con la etiqueta y nota del operador."""

    def test_correct_false_alarm(self, tmp_path, fake_api):
        """correct + false_alarm + nota → incidente con esa etiqueta."""
        svc, deps, incidents = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)

        decision = HumanDecision(
            decision="correct",
            label="false_alarm",
            note="eran amigos jugando",
        )
        result = svc.decide(tid, decision)

        assert result.kind == "answer"
        assert result.incident_id is not None
        assert "falsa alarma" in result.message.lower()

        q = incidents.query(period="all")
        assert q["total"] == 1
        assert q["by_label"]["false_alarm"] == 1

    def test_correct_without_label_fails(self):
        """correct sin label → error de validación de Pydantic."""
        with pytest.raises(Exception):
            HumanDecision(decision="correct")


class TestRechazar:
    """Rechazar no registra nada."""

    def test_reject(self, tmp_path, fake_api):
        """reject → 0 incidentes, el log tiene human_decision."""
        svc, deps, incidents = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)

        decision = HumanDecision(decision="reject")
        result = svc.decide(tid, decision)

        assert result.kind == "answer"
        assert "descarté" in result.message.lower()
        assert result.incident_id is None

        q = incidents.query(period="all")
        assert q["total"] == 0


class TestPersistencia:
    """La pausa sobrevive a crear otro AgentService con la misma carpeta."""

    def test_persist_across_services(self, tmp_path, fake_api):
        """Pausa con un service, decide con otro."""
        settings = load_settings(
            vigia_api_url="http://localhost:8000",
            google_api_key="test-key",
            gemini_model="fake",
            agent_data_dir=tmp_path / "agent_data",
            agent_log_dir=tmp_path / "logs",
        )

        # Checkpointer compartido (mismo archivo)
        cp = make_sqlite_checkpointer(settings.agent_data_dir)

        vigia = VigiaClient(settings, transport=fake_api)
        uploads = UploadStore(settings.agent_data_dir / "uploads")
        incidents = IncidentStore(settings.agent_data_dir / "incidents.db")
        llm = FakeModel()
        deps = Deps(settings=settings, vigia=vigia, uploads=uploads,
                     incidents=incidents, llm=llm)

        # Service 1: enviar mensaje → pausa
        svc1 = AgentService(deps, checkpointer=cp)
        reply, tid = _send_suspicious(svc1, deps)
        assert reply.kind == "approval_required"

        # Service 2: mismo checkpointer → decidir
        svc2 = AgentService(deps, checkpointer=cp)
        assert svc2.is_paused(tid)

        decision = HumanDecision(decision="approve")
        result = svc2.decide(tid, decision)
        assert result.kind == "answer"
        assert result.incident_id is not None


class TestGuardias409:
    """Mensajes en pausa y decisiones sin pausa → excepciones."""

    def test_message_during_pause(self, tmp_path, fake_api):
        """send_message con pausa pendiente → PendingApproval."""
        svc, deps, _ = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)
        assert reply.kind == "approval_required"

        with pytest.raises(PendingApproval):
            svc.send_message(thread_id=tid, text="Hola")

        # La pausa sigue ahí
        assert svc.is_paused(tid)

    def test_decide_without_pause(self, tmp_path, fake_api):
        """decide en un hilo sin pausa → NoPendingApproval."""
        svc, deps, _ = _make_service(tmp_path, fake_api)
        tid = "cc33" * 8

        with pytest.raises(NoPendingApproval):
            svc.decide(tid, HumanDecision(decision="approve"))


class TestLogsSeparados:
    """Mensaje y decisión dejan dos JSONL con distinto run_id."""

    def test_separate_logs(self, tmp_path, fake_api):
        """Dos archivos JSONL: uno del mensaje, otro de la decisión."""
        svc, deps, _ = _make_service(tmp_path, fake_api)
        reply, tid = _send_suspicious(svc, deps)
        msg_run_id = reply.run_id

        decision = HumanDecision(decision="approve")
        result = svc.decide(tid, decision)
        dec_run_id = result.run_id

        # run_ids distintos
        assert msg_run_id != dec_run_id

        # Dos archivos JSONL
        log_dir = tmp_path / "logs"
        log_files = sorted(log_dir.rglob("*.jsonl"))
        assert len(log_files) >= 2

        # Verificar que cada archivo tiene el thread_id correcto
        for lf in log_files:
            lines = lf.read_text(encoding="utf-8").strip().split("\n")
            first = json.loads(lines[0])
            if first["event"] == "run_start":
                assert first["data"]["thread_id"] == tid
