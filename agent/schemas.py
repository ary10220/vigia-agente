"""Esquemas Pydantic del agente: clasificación, borrador, decisión y respuesta.

Alineados con §5, §8 y §10 del diseño. Los usa el router (salida
estructurada del LLM), el flujo de aprobación y el servicio web.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Classification(BaseModel):
    """Salida estructurada del router: intención y datos extraídos del mensaje."""

    intent: Literal["analyze", "history", "model_info", "help", "out_of_scope"]
    mode: Literal["peleas", "interior", "exterior"] | None = None
    camera: str | None = Field(None, max_length=40)
    threshold: float | None = Field(None, ge=0, le=1)
    period: Literal["today", "yesterday", "week", "month", "all"] | None = None
    reason: str = Field(..., max_length=200)


class RouterInput(BaseModel):
    """Datos que recibe el LLM para clasificar (sin upload_id ni rutas)."""

    text: str
    recent_messages: list[dict[str, str]] = Field(default_factory=list)
    pending_summary: str | None = None
    has_video: bool = False


class FlaggedSegment(BaseModel):
    """Tramo de video señalado como sospechoso."""

    start: float
    end: float
    max_score: float


class Draft(BaseModel):
    """Borrador de incidente con hechos puestos por código y resumen del LLM."""

    camera: str | None
    mode: str
    mode_label: str
    video_name: str
    duration_s: float
    verdict: Literal["suspicious"]
    confidence: float
    threshold: float
    flagged_segments: list[FlaggedSegment]
    model_reason: str
    summary: str
    created_at: str


class HumanDecision(BaseModel):
    """Decisión del operador sobre un borrador de incidente."""

    decision: Literal["approve", "correct", "reject"]
    label: Literal["confirmed", "false_alarm", "unclear"] | None = None
    note: str | None = Field(None, max_length=500)
    summary: str | None = Field(None, max_length=1000)
    notify: bool = False

    @model_validator(mode="after")
    def _correct_requires_label(self) -> HumanDecision:
        """'correct' exige que el operador indique una etiqueta."""
        if self.decision == "correct" and self.label is None:
            raise ValueError("La decisión 'correct' requiere una etiqueta (label).")
        return self


class AgentReply(BaseModel):
    """Respuesta del agente al operador (§10 del diseño)."""

    thread_id: str
    run_id: str
    kind: Literal["answer", "question", "approval_required", "error"]
    message: str
    route: str | None = None
    analysis: dict | None = None
    draft: Draft | None = None
    incident_id: int | None = None
    incidents: dict | None = None
    model_info: dict | None = None
    error_code: str | None = None
