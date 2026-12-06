"""Tests de la bitácora SQLite de incidentes.

Verifica inserción, consulta por período, desglose por etiqueta/modo
y notificaciones.
"""

import pytest

from agent.incidents import IncidentStore


def _add_sample(store: IncidentStore, **overrides) -> int:
    """Inserta un incidente de ejemplo con valores por defecto."""
    defaults = dict(
        thread_id="t1",
        run_id="r1",
        camera="caja",
        mode="peleas",
        video_name="clip.mp4",
        model_verdict="suspicious",
        confidence=0.81,
        threshold=0.5,
        flagged_segments=[{"start": 2, "end": 6, "max_score": 0.81}],
        label="confirmed",
        decision="approve",
        summary="Tramos sospechosos entre 2s y 6s.",
    )
    defaults.update(overrides)
    return store.add_incident(**defaults)


class TestAddIncident:
    """Insertar incidentes en la bitácora."""

    def test_insert_returns_id(self, tmp_incidents):
        """Insertar un incidente devuelve un id positivo."""
        inc_id = _add_sample(tmp_incidents)
        assert inc_id >= 1

    def test_multiple_inserts(self, tmp_incidents):
        """Ids incrementales al insertar varios incidentes."""
        id1 = _add_sample(tmp_incidents)
        id2 = _add_sample(tmp_incidents, camera="puerta")
        assert id2 > id1


class TestAddNotification:
    """Insertar notificaciones y marcar el incidente."""

    def test_notification(self, tmp_incidents):
        """Notificación inserta y marca el incidente como notificado."""
        inc_id = _add_sample(tmp_incidents)
        notif_id = tmp_incidents.add_notification(
            incident_id=inc_id, message="Alerta de prueba"
        )
        assert notif_id >= 1

        # Verificar que el incidente está marcado como notificado
        result = tmp_incidents.query(period="all")
        assert result["notified"] == 1


class TestQuery:
    """Consultas por período con distintos datos."""

    def test_empty(self, tmp_incidents):
        """Sin datos, todo en cero."""
        result = tmp_incidents.query(period="all")
        assert result["total"] == 0
        assert result["by_label"]["confirmed"] == 0
        assert result["latest"] == []

    def test_all_period(self, tmp_incidents):
        """Período 'all' devuelve todos los incidentes."""
        _add_sample(tmp_incidents, label="confirmed")
        _add_sample(tmp_incidents, label="false_alarm", decision="correct")
        result = tmp_incidents.query(period="all")
        assert result["total"] == 2
        assert result["by_label"]["confirmed"] == 1
        assert result["by_label"]["false_alarm"] == 1

    def test_today(self, tmp_incidents):
        """Período 'today' incluye incidentes de hoy."""
        _add_sample(tmp_incidents)
        result = tmp_incidents.query(period="today")
        assert result["total"] == 1

    def test_by_camera(self, tmp_incidents):
        """Filtrar por cámara devuelve solo los de esa cámara."""
        _add_sample(tmp_incidents, camera="caja")
        _add_sample(tmp_incidents, camera="puerta")
        result = tmp_incidents.query(period="all", camera="caja")
        assert result["total"] == 1

    def test_by_mode(self, tmp_incidents):
        """El desglose por modo refleja los datos insertados."""
        _add_sample(tmp_incidents, mode="peleas")
        _add_sample(tmp_incidents, mode="interior")
        result = tmp_incidents.query(period="all")
        assert result["by_mode"]["peleas"] == 1
        assert result["by_mode"]["interior"] == 1

    def test_latest_limit(self, tmp_incidents):
        """latest devuelve máximo 5 incidentes."""
        for i in range(8):
            _add_sample(tmp_incidents, camera=f"cam{i}")
        result = tmp_incidents.query(period="all")
        assert len(result["latest"]) == 5

    def test_invalid_period_defaults_to_week(self, tmp_incidents):
        """Período inválido se trata como 'week'."""
        _add_sample(tmp_incidents)
        result = tmp_incidents.query(period="invalido")
        assert result["period"] == "week"
