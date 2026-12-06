"""Tests del registro JSONL por ejecución.

Verifica que los eventos se escriben correctamente, que sanitize()
elimina datos sensibles y que el archivo sigue el formato esperado.
"""

import json

import pytest

from agent.run_log import RunLog


class TestRunLog:
    """Escritura de eventos y formato del archivo."""

    def test_creates_file(self, tmp_run_log):
        """El archivo JSONL se crea al instanciar RunLog."""
        assert tmp_run_log.path.exists()

    def test_event_format(self, tmp_run_log):
        """Cada evento tiene ts, run_id, event y data."""
        tmp_run_log.event("test_event", key="value")
        tmp_run_log.close()

        lines = tmp_run_log.path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert "ts" in entry
        assert entry["run_id"] == tmp_run_log.run_id
        assert entry["event"] == "test_event"
        assert entry["data"]["key"] == "value"

    def test_multiple_events(self, tmp_run_log):
        """Múltiples eventos se escriben en líneas separadas."""
        tmp_run_log.event("event_1", a=1)
        tmp_run_log.event("event_2", b=2)
        tmp_run_log.close()

        lines = tmp_run_log.path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 2

    def test_run_id_format(self, tmp_run_log):
        """El run_id tiene el formato r_ + 12 hex."""
        assert tmp_run_log.run_id.startswith("r_")
        assert len(tmp_run_log.run_id) == 14  # r_ + 12 hex


class TestSanitize:
    """sanitize() elimina claves sensibles, bytes y rutas absolutas."""

    def test_removes_api_key(self):
        """Claves sensibles se reemplazan por [REDACTED]."""
        data = {"api_key": "secret123", "normal": "ok"}
        clean = RunLog.sanitize(data)
        assert clean["api_key"] == "[REDACTED]"
        assert clean["normal"] == "ok"

    def test_removes_bytes(self):
        """Valores bytes se reemplazan por [bytes:N]."""
        data = {"video": b"\x00" * 100}
        clean = RunLog.sanitize(data)
        assert clean["video"] == "[bytes:100]"

    def test_removes_data_image(self):
        """Data URIs de imágenes se redactan."""
        data = {"frame": "data:image/jpeg;base64,/9j/4AAQ..."}
        clean = RunLog.sanitize(data)
        assert clean["frame"] == "[data:image REDACTED]"

    def test_removes_absolute_paths(self):
        """Rutas absolutas se redactan."""
        data = {"path": "C:\\Users\\test\\video.mp4"}
        clean = RunLog.sanitize(data)
        assert clean["path"] == "[path REDACTED]"

    def test_removes_unix_paths(self):
        """Rutas absolutas Unix también se redactan."""
        data = {"path": "/home/user/video.mp4"}
        clean = RunLog.sanitize(data)
        assert clean["path"] == "[path REDACTED]"

    def test_nested_dict(self):
        """Sanitiza recursivamente diccionarios anidados."""
        data = {"inner": {"api_key": "secret", "value": "ok"}}
        clean = RunLog.sanitize(data)
        assert clean["inner"]["api_key"] == "[REDACTED]"
        assert clean["inner"]["value"] == "ok"

    def test_list_of_dicts(self):
        """Sanitiza listas de diccionarios."""
        data = {"items": [{"token": "abc"}, {"name": "ok"}]}
        clean = RunLog.sanitize(data)
        assert clean["items"][0]["token"] == "[REDACTED]"
        assert clean["items"][1]["name"] == "ok"

    def test_preserves_relative_paths(self):
        """Rutas relativas NO se redactan."""
        data = {"path": "agent_data/uploads/u_abc123.mp4"}
        clean = RunLog.sanitize(data)
        assert clean["path"] == "agent_data/uploads/u_abc123.mp4"
