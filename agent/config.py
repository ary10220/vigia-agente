"""Configuración del agente leída desde .env con python-dotenv.

Centraliza URLs, claves, rutas y límites en una dataclass congelada.
Los tests y scripts pueden sobreescribir valores con load_settings(**overrides).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


@dataclass(frozen=True)
class Settings:
    """Valores de configuración del agente, inmutables tras crearse."""

    vigia_api_url: str = "http://localhost:8000"
    google_api_key: str = ""
    gemini_model: str = ""
    agent_data_dir: Path = Path("agent_data")
    agent_log_dir: Path = Path("logs/agente")
    max_tool_calls: int = 4
    api_connect_timeout: float = 3.0
    api_read_timeout: float = 180.0
    llm_timeout: float = 30.0
    # SMTP para notify_supervisor (opcional). Si falta SMTP_USER / SMTP_PASSWORD
    # / SMTP_TO, notify_supervisor queda simulado (D09).
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_timeout: float = 15.0


def load_settings(**overrides: object) -> Settings:
    """Crea Settings leyendo .env y aplicando sobreescrituras.

    Args:
        **overrides: valores que pisan lo que diga .env, pensado para
            tests y scripts (D13).

    Returns:
        Settings congelada lista para inyectar.
    """
    # Lee .env sin modificar os.environ (evita efectos colaterales)
    env = dotenv_values(".env")

    raw: dict[str, object] = {
        "vigia_api_url": env.get("VIGIA_API_URL", Settings.vigia_api_url),
        "google_api_key": env.get("GOOGLE_API_KEY", Settings.google_api_key),
        "gemini_model": env.get("GEMINI_MODEL", Settings.gemini_model),
        "agent_data_dir": Path(env.get("AGENT_DATA_DIR", str(Settings.agent_data_dir))),
        "agent_log_dir": Path(env.get("AGENT_LOG_DIR", str(Settings.agent_log_dir))),
        "max_tool_calls": int(env.get("MAX_TOOL_CALLS", str(Settings.max_tool_calls))),
        "api_connect_timeout": float(
            env.get("API_CONNECT_TIMEOUT", str(Settings.api_connect_timeout))
        ),
        "api_read_timeout": float(
            env.get("API_READ_TIMEOUT", str(Settings.api_read_timeout))
        ),
        "llm_timeout": float(env.get("LLM_TIMEOUT", str(Settings.llm_timeout))),
        "smtp_host": env.get("SMTP_HOST", Settings.smtp_host),
        "smtp_port": int(env.get("SMTP_PORT", str(Settings.smtp_port))),
        "smtp_user": env.get("SMTP_USER", Settings.smtp_user),
        # El App Password de Gmail viene con espacios; los quitamos.
        "smtp_password": (env.get("SMTP_PASSWORD", Settings.smtp_password) or "").replace(" ", ""),
        "smtp_from": env.get("SMTP_FROM", Settings.smtp_from),
        "smtp_to": env.get("SMTP_TO", Settings.smtp_to),
        "smtp_timeout": float(env.get("SMTP_TIMEOUT", str(Settings.smtp_timeout))),
    }

    # Las sobreescrituras del llamante pisan todo
    raw.update(overrides)

    return Settings(**raw)  # type: ignore[arg-type]
