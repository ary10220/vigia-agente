"""Estado del agente y contexto de ejecución (versión mínima para Fase 1).

La Fase 2 completa AgentState con los campos del grafo. Por ahora solo
definimos AgentContext (dependencias, log y contadores) y Deps.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent.config import Settings
from agent.incidents import IncidentStore
from agent.run_log import RunLog
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient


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


@dataclass
class AgentContext:
    """Contexto de una ejecución individual (un mensaje o una decisión).

    No se persiste en el checkpoint: se crea nuevo en cada invoke().
    """

    deps: Deps
    log: RunLog
    tool_calls: int = field(default=0)
    llm_calls: int = field(default=0)
