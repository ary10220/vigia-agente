"""Registro JSONL por ejecución del agente.

Cada llamada a /agente/mensaje o /agente/decision crea un archivo
logs/agente/AAAA-MM-DD/<run_id>.jsonl con una línea por evento.
Nunca se escriben claves, bytes de video ni frames en base64.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Bolivia UTC-4
_BOT = timezone(timedelta(hours=-4))

# Claves que se eliminan de los datos antes de loguear
_SENSITIVE_KEYS = {"api_key", "google_api_key", "secret", "token", "password"}

# Patrón para detectar data URIs de imágenes
_DATA_IMAGE_RE = re.compile(r"^data:image/", re.IGNORECASE)

# Patrón para detectar rutas absolutas (Windows y Unix)
_ABS_PATH_RE = re.compile(r"^([A-Za-z]:\\|/[a-z]|/home|/tmp|/Users|C:\\)", re.IGNORECASE)


class RunLog:
    """Log JSONL de una ejecución individual del agente.

    Args:
        log_dir: directorio base de logs (settings.agent_log_dir).
        thread_id: hilo de conversación.
        kind: tipo de ejecución ('message' o 'decision').
    """

    def __init__(self, log_dir: Path, thread_id: str, kind: str) -> None:
        self.run_id = f"r_{os.urandom(6).hex()}"
        self.thread_id = thread_id
        self.kind = kind

        # Crear directorio del día: logs/agente/AAAA-MM-DD/
        today = datetime.now(_BOT).strftime("%Y-%m-%d")
        day_dir = log_dir / today
        day_dir.mkdir(parents=True, exist_ok=True)

        self._path = day_dir / f"{self.run_id}.jsonl"
        self._file = open(self._path, "a", encoding="utf-8")

    def event(self, name: str, **data: Any) -> None:
        """Escribe un evento al log JSONL.

        Args:
            name: nombre del evento (run_start, tool_call, etc.).
            **data: datos del evento (se sanitizan antes de escribir).
        """
        entry = {
            "ts": datetime.now(_BOT).isoformat(),
            "run_id": self.run_id,
            "event": name,
            "data": self.sanitize(data),
        }
        self._file.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        self._file.flush()

    @staticmethod
    def sanitize(data: dict[str, Any]) -> dict[str, Any]:
        """Elimina claves sensibles, bytes, data URIs y rutas absolutas.

        Se aplica recursivamente a diccionarios anidados. Nunca
        modifica el diccionario original: devuelve una copia limpia.

        Args:
            data: diccionario a limpiar.

        Returns:
            Copia del diccionario sin datos sensibles.
        """
        clean: dict[str, Any] = {}
        for key, value in data.items():
            # Claves sensibles
            if key.lower() in _SENSITIVE_KEYS:
                clean[key] = "[REDACTED]"
            elif isinstance(value, bytes):
                clean[key] = f"[bytes:{len(value)}]"
            elif isinstance(value, str):
                if _DATA_IMAGE_RE.match(value):
                    clean[key] = "[data:image REDACTED]"
                elif _ABS_PATH_RE.match(value):
                    clean[key] = "[path REDACTED]"
                else:
                    clean[key] = value
            elif isinstance(value, dict):
                clean[key] = RunLog.sanitize(value)
            elif isinstance(value, list):
                clean[key] = [
                    RunLog.sanitize(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                clean[key] = value
        return clean

    def close(self) -> None:
        """Cierra el archivo de log."""
        self._file.close()

    @property
    def path(self) -> Path:
        """Ruta del archivo JSONL de esta ejecución."""
        return self._path
