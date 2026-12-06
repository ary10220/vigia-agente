"""Tests del cliente HTTP de la API de Vigía.

Verifica health, modes, metrics y predict con MockTransport,
incluyendo errores de conexión, timeout y códigos HTTP.
"""

from pathlib import Path

import pytest

from agent.errors import AgentError
from agent.vigia_client import VigiaClient
from tests.agent.conftest import FakeAPIConfig


class TestHealth:
    """GET /health con la API arriba y abajo."""

    def test_health_ok(self, tmp_settings, fake_api):
        client = VigiaClient(tmp_settings, transport=fake_api)
        result = client.health()
        assert result["status"] == "ok"
        assert result["model_loaded"] is True

    def test_health_connection_refused(self, tmp_settings, fake_api_config, fake_api):
        fake_api_config.force_connect_error = True
        client = VigiaClient(tmp_settings, transport=fake_api)
        with pytest.raises(AgentError) as exc_info:
            client.health()
        assert exc_info.value.code == "api_down"

    def test_health_timeout(self, tmp_settings, fake_api_config, fake_api):
        fake_api_config.force_timeout = True
        client = VigiaClient(tmp_settings, transport=fake_api)
        with pytest.raises(AgentError) as exc_info:
            client.health()
        assert exc_info.value.code == "api_timeout"


class TestModes:
    """GET /modes devuelve la lista de modos."""

    def test_modes_list(self, tmp_settings, fake_api):
        client = VigiaClient(tmp_settings, transport=fake_api)
        modes = client.modes()
        assert len(modes) == 3
        ids = [m["id"] for m in modes]
        assert "peleas" in ids
        assert "interior" in ids
        assert "exterior" in ids


class TestMetrics:
    """GET /metrics con modelo válido e inválido."""

    def test_metrics_ok(self, tmp_settings, fake_api):
        client = VigiaClient(tmp_settings, transport=fake_api)
        result = client.metrics("mobilenet_lstm")
        assert result["model"] == "mobilenet_lstm"
        assert "final" in result

    def test_metrics_unknown_model(self, tmp_settings, fake_api):
        client = VigiaClient(tmp_settings, transport=fake_api)
        with pytest.raises(AgentError) as exc_info:
            client.metrics("modelo_inexistente")
        assert exc_info.value.code == "invalid_input"


class TestPredict:
    """POST /predict con video exitoso y errores HTTP."""

    def test_predict_suspicious(self, tmp_settings, fake_api, tmp_path):
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        result = client.predict(video, "test.mp4", mode="peleas")
        assert result["verdict"] == "suspicious"
        assert result["confidence"] == 0.81

    def test_predict_400(self, tmp_settings, fake_api_config, fake_api, tmp_path):
        fake_api_config.force_status = 400
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        with pytest.raises(AgentError) as exc_info:
            client.predict(video, "test.mp4")
        assert exc_info.value.code == "invalid_input"

    def test_predict_413(self, tmp_settings, fake_api_config, fake_api, tmp_path):
        fake_api_config.force_status = 413
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        with pytest.raises(AgentError) as exc_info:
            client.predict(video, "test.mp4")
        assert exc_info.value.code == "invalid_input"

    def test_predict_503(self, tmp_settings, fake_api_config, fake_api, tmp_path):
        fake_api_config.force_status = 503
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        with pytest.raises(AgentError) as exc_info:
            client.predict(video, "test.mp4")
        assert exc_info.value.code == "mode_unavailable"

    def test_predict_500(self, tmp_settings, fake_api_config, fake_api, tmp_path):
        fake_api_config.force_status = 500
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        with pytest.raises(AgentError) as exc_info:
            client.predict(video, "test.mp4")
        assert exc_info.value.code == "api_error"

    def test_predict_connection_refused(self, tmp_settings, fake_api_config, fake_api, tmp_path):
        fake_api_config.force_connect_error = True
        client = VigiaClient(tmp_settings, transport=fake_api)
        video = tmp_path / "test.mp4"
        video.write_bytes(b"\x00" * 100)
        with pytest.raises(AgentError) as exc_info:
            client.predict(video, "test.mp4")
        assert exc_info.value.code == "api_down"
