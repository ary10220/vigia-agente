"""Bitácora SQLite de incidentes y notificaciones.

Esquema alineado con §11 del diseño: guarda el veredicto del modelo y
la etiqueta del operador juntos para poder medir falsas alarmas.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Zona horaria de Bolivia (UTC-4, sin horario de verano)
_BOT = timezone(timedelta(hours=-4))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    camera TEXT,
    mode TEXT NOT NULL,
    video_name TEXT NOT NULL,
    model_verdict TEXT NOT NULL,
    confidence REAL NOT NULL,
    threshold REAL NOT NULL,
    flagged_segments TEXT NOT NULL,
    label TEXT NOT NULL CHECK (label IN ('confirmed','false_alarm','unclear')),
    decision TEXT NOT NULL CHECK (decision IN ('approve','correct')),
    summary TEXT NOT NULL,
    operator_note TEXT,
    notified INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'simulado',
    message TEXT NOT NULL
);
"""

# Períodos soportados y su ventana en días
_PERIOD_DAYS: dict[str, int | None] = {
    "today": 0,
    "yesterday": 1,
    "week": 7,
    "month": 30,
    "all": None,
}


class IncidentStore:
    """Bitácora de incidentes registrados por el operador.

    Args:
        db_path: ruta al archivo SQLite. Se crea si no existe.
    """

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)

    def add_incident(
        self,
        *,
        thread_id: str,
        run_id: str,
        camera: str | None,
        mode: str,
        video_name: str,
        model_verdict: str,
        confidence: float,
        threshold: float,
        flagged_segments: list[dict[str, Any]],
        label: str,
        decision: str,
        summary: str,
        operator_note: str | None = None,
        notified: bool = False,
    ) -> int:
        """Registra un incidente aprobado o corregido por el operador.

        Args:
            thread_id: hilo de conversación.
            run_id: ejecución que lo produjo.
            camera: cámara identificada por el operador (opcional).
            mode: modo de inferencia usado.
            video_name: nombre original del video.
            model_verdict: veredicto del modelo (suspicious/normal).
            confidence: confianza del modelo.
            threshold: umbral aplicado.
            flagged_segments: tramos señalados como JSON serializable.
            label: etiqueta del operador (confirmed, false_alarm, unclear).
            decision: decisión (approve, correct).
            summary: resumen del incidente.
            operator_note: nota libre del operador.
            notified: si ya se notificó al supervisor.

        Returns:
            id del incidente insertado.
        """
        now = datetime.now(_BOT).isoformat()
        cursor = self._conn.execute(
            """
            INSERT INTO incidents
                (created_at, thread_id, run_id, camera, mode, video_name,
                 model_verdict, confidence, threshold, flagged_segments,
                 label, decision, summary, operator_note, notified)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now, thread_id, run_id, camera, mode, video_name,
                model_verdict, confidence, threshold,
                json.dumps(flagged_segments),
                label, decision, summary, operator_note,
                1 if notified else 0,
            ),
        )
        self._conn.commit()
        return cursor.lastrowid  # type: ignore[return-value]

    def add_notification(self, *, incident_id: int, message: str, channel: str = "simulado") -> int:
        """Registra una notificación (simulada) asociada a un incidente.

        Args:
            incident_id: id del incidente notificado.
            message: texto de la notificación.
            channel: canal (siempre 'simulado' por D09).

        Returns:
            id de la notificación insertada.
        """
        now = datetime.now(_BOT).isoformat()
        cursor = self._conn.execute(
            "INSERT INTO notifications (incident_id, created_at, channel, message) VALUES (?, ?, ?, ?)",
            (incident_id, now, channel, message),
        )
        # Marcar el incidente como notificado
        self._conn.execute(
            "UPDATE incidents SET notified = 1 WHERE id = ?",
            (incident_id,),
        )
        self._conn.commit()
        return cursor.lastrowid  # type: ignore[return-value]

    def query(self, period: str = "week", camera: str | None = None) -> dict[str, Any]:
        """Consulta incidentes por período y cámara opcional.

        Args:
            period: today, yesterday, week (7 días), month (30 días) o all.
            camera: filtrar por cámara (opcional).

        Returns:
            Diccionario con conteos, desglose por etiqueta y modo,
            cantidad de notificados, y los 5 más recientes.
        """
        if period not in _PERIOD_DAYS:
            period = "week"

        # Construir el rango de fechas
        now = datetime.now(_BOT)
        days = _PERIOD_DAYS[period]

        where_parts: list[str] = []
        params: list[Any] = []

        if days is not None:
            if period == "today":
                # Desde el inicio de hoy
                start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif period == "yesterday":
                # Todo el día de ayer
                start = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                end = now.replace(hour=0, minute=0, second=0, microsecond=0)
                where_parts.append("created_at >= ? AND created_at < ?")
                params.extend([start.isoformat(), end.isoformat()])
            else:
                start = now - timedelta(days=days)

            if period != "yesterday":
                where_parts.append("created_at >= ?")
                params.append(start.isoformat())

        if camera is not None:
            where_parts.append("camera = ?")
            params.append(camera)

        where_clause = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

        # Total
        row = self._conn.execute(
            f"SELECT COUNT(*) as total FROM incidents {where_clause}", params
        ).fetchone()
        total = row["total"]

        # Desglose por etiqueta
        by_label: dict[str, int] = {"confirmed": 0, "false_alarm": 0, "unclear": 0}
        for r in self._conn.execute(
            f"SELECT label, COUNT(*) as n FROM incidents {where_clause} GROUP BY label", params
        ):
            by_label[r["label"]] = r["n"]

        # Desglose por modo
        by_mode: dict[str, int] = {}
        for r in self._conn.execute(
            f"SELECT mode, COUNT(*) as n FROM incidents {where_clause} GROUP BY mode", params
        ):
            by_mode[r["mode"]] = r["n"]

        # Notificados
        if where_parts:
            notified_sql = f"SELECT COUNT(*) as n FROM incidents {where_clause} AND notified = 1"
        else:
            notified_sql = "SELECT COUNT(*) as n FROM incidents WHERE notified = 1"
        notified = self._conn.execute(notified_sql, params).fetchone()["n"]

        # Últimos 5
        latest_rows = self._conn.execute(
            f"SELECT id, created_at, camera, mode, label FROM incidents {where_clause} ORDER BY id DESC LIMIT 5",
            params,
        ).fetchall()
        latest = [
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "camera": r["camera"],
                "mode": r["mode"],
                "label": r["label"],
            }
            for r in latest_rows
        ]

        # Rango de fechas para la respuesta
        from_date = params[0] if params and isinstance(params[0], str) else None
        to_date = now.isoformat()

        return {
            "period": period,
            "from": from_date,
            "to": to_date,
            "total": total,
            "by_label": by_label,
            "by_mode": by_mode,
            "notified": notified,
            "latest": latest,
        }

    def close(self) -> None:
        """Cierra la conexión a la base de datos."""
        self._conn.close()
