"""Servicio del agente: orquesta el grafo con log y contexto.

AgentService es la fachada que usan la API web y la CLI para
enviar mensajes y decisiones al agente. Maneja la pausa de
aprobación (§8.3): bloquea mensajes nuevos mientras hay un
borrador pendiente, y solo acepta decisiones cuando hay pausa.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Checkpointer, Command

from agent.errors import NoPendingApproval, PendingApproval
from agent.graph import build_graph
from agent.run_log import RunLog
from agent.schemas import AgentReply, Draft, HumanDecision
from agent.state import AgentContext, Deps


def make_sqlite_checkpointer(data_dir: Path) -> SqliteSaver:
    """Crea un SqliteSaver persistente en agent_data/checkpoints.db.

    Usa check_same_thread=False porque FastAPI atiende en varios hilos.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(data_dir / "checkpoints.db"), check_same_thread=False)
    return SqliteSaver(conn)


class AgentService:
    """Orquesta el grafo del agente con persistencia y log.

    Args:
        deps: dependencias inyectables (settings, llm, vigia, etc.).
        checkpointer: persistencia de estado (por defecto MemorySaver).
    """

    def __init__(self, deps: Deps, checkpointer: Checkpointer | None = None) -> None:
        self._deps = deps
        self._checkpointer = checkpointer or MemorySaver()
        self._graph = build_graph(self._checkpointer)

    def _config(self, thread_id: str) -> dict[str, Any]:
        """Configuración de LangGraph para un hilo."""
        return {"configurable": {"thread_id": thread_id}}

    def is_paused(self, thread_id: str) -> bool:
        """Verifica si un hilo tiene un borrador esperando decisión."""
        state = self._graph.get_state(self._config(thread_id))
        return bool(state.next)

    def get_pending_draft(self, thread_id: str) -> dict[str, Any] | None:
        """Devuelve el borrador pendiente de un hilo pausado, o None."""
        state = self._graph.get_state(self._config(thread_id))
        if not state.next:
            return None
        # El draft está en el estado del grafo
        values = state.values or {}
        return values.get("draft")

    def send_message(
        self,
        thread_id: str | None = None,
        text: str = "",
        upload_id: str | None = None,
    ) -> AgentReply:
        """Envía un mensaje al agente y devuelve la respuesta.

        Lanza PendingApproval si el hilo tiene un borrador pendiente.

        Args:
            thread_id: hilo de conversación (se genera uno si es None).
            text: texto del operador.
            upload_id: id del video subido (opcional).

        Returns:
            AgentReply con la respuesta del agente.

        Raises:
            PendingApproval: si el hilo tiene un borrador pendiente.
        """
        if not thread_id:
            thread_id = os.urandom(16).hex()

        # Detalle 1 del análisis: rechazar si hay pausa pendiente
        if self.is_paused(thread_id):
            raise PendingApproval()

        log = RunLog(
            self._deps.settings.agent_log_dir,
            thread_id=thread_id,
            kind="message",
        )

        ctx = AgentContext(deps=self._deps, log=log)

        start = time.monotonic()
        try:
            input_state: dict[str, Any] = {
                "user_text": text,
                "upload_id": upload_id,
            }

            config = self._config(thread_id)
            result = self._graph.invoke(input_state, config=config, context=ctx)

            duration_ms = round((time.monotonic() - start) * 1000)

            # Verificar si el grafo se pausó (approval con interrupt)
            if self.is_paused(thread_id):
                draft_data = result.get("draft")
                draft = Draft.model_validate(draft_data) if draft_data else None
                message = ""
                if draft:
                    message = draft.summary + "\n\n¿Lo registro? Puedes aprobarlo, corregirlo o rechazarlo."

                log.event("reply", kind="approval_required",
                          message=message[:200], route="analyze")
                log.event("run_end", duration_ms=duration_ms,
                          tool_calls=ctx.tool_calls, llm_calls=ctx.llm_calls)

                return AgentReply(
                    thread_id=thread_id,
                    run_id=log.run_id,
                    kind="approval_required",
                    message=message,
                    route="analyze",
                    analysis=result.get("analysis"),
                    draft=draft,
                )

            # Respuesta normal (sin pausa)
            reply_data = result.get("reply") or {}
            kind = reply_data.get("kind", "error")
            message = reply_data.get("message", "")
            route = reply_data.get("route")

            return AgentReply(
                thread_id=thread_id,
                run_id=log.run_id,
                kind=kind,
                message=message,
                route=route,
                analysis=reply_data.get("analysis"),
                incidents=reply_data.get("incidents"),
                model_info=reply_data.get("model_info"),
                error_code=reply_data.get("error_code"),
            )

        except Exception as exc:
            log.event("error", code="internal", technical_detail=str(exc))
            return AgentReply(
                thread_id=thread_id,
                run_id=log.run_id,
                kind="error",
                message="Ocurrió un error interno. Intenta de nuevo.",
                error_code="internal",
            )
        finally:
            log.close()

    def decide(self, thread_id: str, decision: HumanDecision) -> AgentReply:
        """Envía la decisión del operador sobre un borrador pendiente.

        La decisión es otra ejecución con su propio RunLog.

        Args:
            thread_id: hilo con el borrador pendiente.
            decision: decisión del operador.

        Returns:
            AgentReply con la confirmación o el rechazo.

        Raises:
            NoPendingApproval: si el hilo no tiene pausa.
        """
        if not self.is_paused(thread_id):
            raise NoPendingApproval()

        log = RunLog(
            self._deps.settings.agent_log_dir,
            thread_id=thread_id,
            kind="decision",
        )

        ctx = AgentContext(deps=self._deps, log=log)

        start = time.monotonic()
        try:
            config = self._config(thread_id)
            result = self._graph.invoke(
                Command(resume=decision.model_dump()),
                config=config,
                context=ctx,
            )

            duration_ms = round((time.monotonic() - start) * 1000)

            reply_data = result.get("reply") or {}
            kind = reply_data.get("kind", "answer")
            message = reply_data.get("message", "")

            log.event("run_end", duration_ms=duration_ms,
                      tool_calls=ctx.tool_calls, llm_calls=ctx.llm_calls)

            return AgentReply(
                thread_id=thread_id,
                run_id=log.run_id,
                kind=kind,
                message=message,
                route=reply_data.get("route"),
                incident_id=result.get("incident_id"),
                error_code=reply_data.get("error_code"),
            )

        except Exception as exc:
            log.event("error", code="internal", technical_detail=str(exc))
            return AgentReply(
                thread_id=thread_id,
                run_id=log.run_id,
                kind="error",
                message="Ocurrió un error al procesar la decisión.",
                error_code="internal",
            )
        finally:
            log.close()
