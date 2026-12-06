"""Estado del agente, dependencias y contexto de ejecución.

AgentState es el TypedDict que persiste en el checkpoint de LangGraph.
AgentContext viaja fuera del checkpoint (dependencias, log, contadores).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from agent.config import Settings
from agent.incidents import IncidentStore
from agent.run_log import RunLog
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient


class AgentState(TypedDict, total=False):
    """Estado del grafo — se persiste entre turnos del mismo hilo.

    Los campos de TURN_FIELDS se limpian en start_turn para que
    cada turno empiece sin arrastrar datos del anterior.
    """

    # Persisten entre turnos
    messages: list[dict[str, str]]
    pending: dict[str, Any] | None

    # Se limpian en start_turn
    run_id: str
    user_text: str
    upload_id: str | None
    classification: dict[str, Any] | None
    route: str | None
    analysis: dict[str, Any] | None
    draft: dict[str, Any] | None
    decision: dict[str, Any] | None
    incident_id: int | None
    notified: bool
    reply: dict[str, Any] | None
    error: dict[str, Any] | None


# Campos que se limpian al inicio de cada turno
TURN_FIELDS: list[str] = [
    "run_id", "user_text", "upload_id", "classification", "route",
    "analysis", "draft", "decision", "incident_id", "notified",
    "reply", "error",
]


@dataclass
class Deps:
    """Dependencias inyectables del agente.

    Agrupa los servicios que necesitan los nodos y herramientas,
    para poder reemplazarlos en tests.
    """

    settings: Settings
    vigia: VigiaClient
    uploads: UploadStore
    incidents: IncidentStore
    llm: Any = None  # LanguageModel, Any para evitar importación circular


@dataclass
class AgentContext:
    """Contexto de una ejecución individual (un mensaje o una decisión).

    No se persiste en el checkpoint: se crea nuevo en cada invoke().
    """

    deps: Deps
    log: RunLog
    tool_calls: int = field(default=0)
    llm_calls: int = field(default=0)
