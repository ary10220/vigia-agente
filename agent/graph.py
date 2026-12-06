"""Grafo del agente con router, especialistas, aprobación y redacción.

Los nodos leen el AgentContext desde el runtime de LangGraph
(CONFIG_KEY_RUNTIME). Las decisiones de ruta las toma choose_route
(código puro), el LLM solo clasifica y redacta.

Fase 3: analyze con suspicious → prepare_draft → approval (interrupt)
→ register/reject → compose.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from langgraph.config import CONFIG_KEY_RUNTIME, get_config
from langgraph.graph import END, StateGraph
from langgraph.types import Checkpointer, Command, interrupt

from agent.llm import LLMUnavailable
from agent.schemas import Classification, HumanDecision, RouterInput
from agent.state import AgentContext, AgentState, TURN_FIELDS
from agent.tools import run_tool

# Bolivia UTC-4
_BOT = timezone(timedelta(hours=-4))

# Máximo de mensajes en el historial (§5.1)
_MAX_MESSAGES = 12
_CONTEXT_MESSAGES = 6


def _get_ctx() -> AgentContext:
    """Obtiene el AgentContext del runtime de LangGraph."""
    cfg = get_config()
    runtime = cfg["configurable"][CONFIG_KEY_RUNTIME]
    return runtime.context


# --- Nodos ------------------------------------------------------------------


def start_turn(state: AgentState) -> dict[str, Any]:
    """Limpia campos del turno anterior y prepara el nuevo."""
    ctx = _get_ctx()
    updates: dict[str, Any] = {}
    for f in TURN_FIELDS:
        if f == "run_id":
            updates["run_id"] = ctx.log.run_id
        elif f == "user_text":
            # Preservar el texto que llegó en el input de este turno
            updates["user_text"] = state.get("user_text", "")
        elif f == "upload_id":
            # Preservar el upload_id que llegó en el input de este turno
            updates["upload_id"] = state.get("upload_id")
        elif f == "notified":
            updates["notified"] = False
        else:
            updates[f] = None

    # Agregar el mensaje del usuario a messages (máx. 12)
    messages = list(state.get("messages") or [])
    user_text = state.get("user_text", "")
    if user_text:
        messages.append({"role": "user", "text": user_text})
        if len(messages) > _MAX_MESSAGES:
            messages = messages[-_MAX_MESSAGES:]
    updates["messages"] = messages

    ctx.log.event("run_start",
                  thread_id=ctx.log.thread_id,
                  kind=ctx.log.kind,
                  llm_model=ctx.deps.llm.name if ctx.deps.llm else "none",
                  prompt_versions=getattr(ctx.deps.llm, "prompt_versions", {}),
                  vigia_api_url=ctx.deps.settings.vigia_api_url)

    ctx.log.event("input",
                  text=user_text[:1000] if user_text else "",
                  has_video=state.get("upload_id") is not None,
                  video_name="(adjunto)" if state.get("upload_id") else None)

    return updates


def router(state: AgentState) -> dict[str, Any]:
    """Clasifica la intención del operador usando el LLM."""
    ctx = _get_ctx()
    user_text = state.get("user_text", "")
    messages = state.get("messages") or []

    # Preparar resumen del pendiente
    pending = state.get("pending")
    pending_summary = None
    if pending:
        missing = []
        if not pending.get("upload_id"):
            missing.append("video")
        if not pending.get("mode"):
            missing.append("modo")
        if missing:
            pending_summary = f"Hay un análisis esperando: falta {', '.join(missing)}"

    router_input = RouterInput(
        text=user_text,
        recent_messages=messages[-_CONTEXT_MESSAGES:],
        pending_summary=pending_summary,
        has_video=state.get("upload_id") is not None,
    )

    start = time.monotonic()
    try:
        classification = ctx.deps.llm.classify(router_input)
        llm_ms = round((time.monotonic() - start) * 1000)
        ctx.llm_calls += 1

        ctx.log.event("router", **classification.model_dump(), llm_ms=llm_ms)

        return {"classification": classification.model_dump()}

    except LLMUnavailable as exc:
        ctx.log.event("error", code="llm_unavailable", technical_detail=str(exc))
        from agent import errors
        err = errors.llm_unavailable(str(exc))
        return {
            "error": {"code": err.code, "user_message": err.user_message},
            "route": "error",
        }


def choose_route(state: AgentState) -> str:
    """Elige la ruta según la clasificación y el estado (código puro).

    Reglas de §5.2: mezcla la clasificación con pending, verifica
    que haya video y modo para analyze, y elige el especialista.
    """
    # Si el router falló
    if state.get("route") == "error" or state.get("error"):
        return "compose"

    cls = state.get("classification") or {}
    intent = cls.get("intent", "help")

    if intent == "out_of_scope":
        return "out_of_scope"
    if intent == "help":
        return "help"
    if intent == "model_info":
        return "model_info"
    if intent == "history":
        return "history"

    # analyze: mezclar con pending
    if intent == "analyze":
        pending = dict(state.get("pending") or {})

        # Lo nuevo pisa a lo viejo
        if cls.get("mode"):
            pending["mode"] = cls["mode"]
        if state.get("upload_id"):
            pending["upload_id"] = state["upload_id"]
        if cls.get("camera"):
            pending["camera"] = cls["camera"]
        if cls.get("threshold") is not None:
            pending["threshold"] = cls["threshold"]

        # Verificar qué falta
        if not pending.get("upload_id"):
            return "ask_info"
        if not pending.get("mode"):
            return "ask_info"

        return "analyze"

    return "help"


def _update_pending(state: AgentState) -> dict[str, Any]:
    """Actualiza pending con los datos de la clasificación."""
    cls = state.get("classification") or {}
    pending = dict(state.get("pending") or {})

    if cls.get("mode"):
        pending["mode"] = cls["mode"]
    if state.get("upload_id"):
        pending["upload_id"] = state["upload_id"]
    if cls.get("camera"):
        pending["camera"] = cls["camera"]
    if cls.get("threshold") is not None:
        pending["threshold"] = cls["threshold"]

    return pending


def ask_info(state: AgentState) -> dict[str, Any]:
    """Pregunta lo que falta para analizar (video o modo)."""
    ctx = _get_ctx()
    pending = _update_pending(state)

    missing = []
    if not pending.get("upload_id"):
        missing.append("video")
    if not pending.get("mode"):
        missing.append("modo")

    ctx.log.event("route", route="ask_info", missing=missing)

    if "video" in missing and "modo" in missing:
        message = "Necesito que adjuntes el video y me digas qué quieres revisar."
    elif "video" in missing:
        message = "Necesito que adjuntes el video que quieres revisar."
    else:
        message = (
            '¿Qué quieres revisar: **peleas**, o **riesgo de robo o asalto** '
            'en un **interior** (tienda, oficina) o en un **exterior** '
            '(calle, estacionamiento)?'
        )

    reply = {
        "kind": "question",
        "message": message,
        "route": "ask_info",
    }
    ctx.log.event("reply", **reply)

    # Agregar respuesta al historial
    messages = list(state.get("messages") or [])
    messages.append({"role": "agent", "text": message})

    return {"pending": pending, "reply": reply, "route": "ask_info", "messages": messages}


def out_of_scope(state: AgentState) -> dict[str, Any]:
    """Negativa fija: explica qué no hace y qué sí puede hacer."""
    ctx = _get_ctx()
    ctx.log.event("route", route="out_of_scope")

    message = (
        "Eso está fuera de lo que puedo hacer. Vigía Asistente puede:\n"
        "- **Analizar** un video para detectar comportamiento sospechoso\n"
        "- **Consultar** el historial de incidentes registrados\n"
        "- **Informar** sobre la confiabilidad de los modos de análisis\n\n"
        "No puedo identificar personas, contactar a nadie ni opinar sobre "
        "temas ajenos a la vigilancia."
    )

    reply = {"kind": "answer", "message": message, "route": "out_of_scope"}
    ctx.log.event("reply", **reply)

    messages = list(state.get("messages") or [])
    messages.append({"role": "agent", "text": message})

    return {"reply": reply, "route": "out_of_scope", "messages": messages}


def help_node(state: AgentState) -> dict[str, Any]:
    """Lista fija de capacidades con un ejemplo de cada una."""
    ctx = _get_ctx()
    ctx.log.event("route", route="help")

    message = (
        "¡Hola! Soy Vigía Asistente. Puedo ayudarte con:\n\n"
        '- **Analizar un video**: "Revisa si hay una pelea en este video"\n'
        '- **Historial de incidentes**: "¿Cuántas alertas hubo esta semana?"\n'
        '- **Info del modelo**: "¿Qué tan confiable es el modo peleas?"\n\n'
        "Para analizar, adjunta el video y dime qué quieres revisar "
        "(peleas, riesgo en interior o en exterior)."
    )

    reply = {"kind": "answer", "message": message, "route": "help"}
    ctx.log.event("reply", **reply)

    messages = list(state.get("messages") or [])
    messages.append({"role": "agent", "text": message})

    return {"reply": reply, "route": "help", "messages": messages}


def model_info(state: AgentState) -> dict[str, Any]:
    """Consulta métricas del modelo y va a compose."""
    ctx = _get_ctx()
    cls = state.get("classification") or {}
    mode = cls.get("mode")

    ctx.log.event("route", route="model_info", mode=mode)

    result = run_tool(ctx, "model_info", "get_model_info", mode=mode)

    return {"analysis": result.data if result.ok else None, "route": "model_info"}


def history(state: AgentState) -> dict[str, Any]:
    """Consulta incidentes por período y va a compose."""
    ctx = _get_ctx()
    cls = state.get("classification") or {}
    period = cls.get("period") or "week"
    camera = cls.get("camera")

    ctx.log.event("route", route="history", period=period, camera=camera)

    result = run_tool(ctx, "history", "query_incidents", period=period, camera=camera)

    return {"analysis": result.data if result.ok else None, "route": "history"}


def analyze(state: AgentState) -> dict[str, Any]:
    """Envía el video a la API y procesa el resultado."""
    ctx = _get_ctx()
    pending = _update_pending(state)

    upload_id = pending.get("upload_id", "")
    mode = pending.get("mode", "peleas")
    threshold = pending.get("threshold")

    ctx.log.event("route", route="analyze", upload_id=upload_id, mode=mode)

    result = run_tool(
        ctx, "analyze", "analyze_video",
        upload_id=upload_id, mode=mode, threshold=threshold,
    )

    updates: dict[str, Any] = {"route": "analyze"}

    if result.ok:
        updates["analysis"] = result.data
        updates["pending"] = None
    else:
        updates["error"] = {
            "code": result.error.code if result.error else "unknown",
            "user_message": result.error.user_message if result.error else "",
        }

    return updates


def after_analyze(state: AgentState) -> str:
    """Ruta condicional tras analyze: suspicious → borrador, otro → compose."""
    if state.get("error"):
        return "compose"
    analysis = state.get("analysis") or {}
    if analysis.get("verdict") == "suspicious":
        return "prepare_draft"
    return "compose"


def prepare_draft(state: AgentState) -> dict[str, Any]:
    """Arma el borrador de incidente con hechos del análisis y resumen del LLM."""
    ctx = _get_ctx()
    analysis = state.get("analysis") or {}
    cls = state.get("classification") or {}

    now = datetime.now(_BOT).isoformat()

    draft_data: dict[str, Any] = {
        "camera": cls.get("camera"),
        "mode": analysis.get("mode", "peleas"),
        "mode_label": analysis.get("mode_label", analysis.get("mode", "peleas")),
        "video_name": analysis.get("video_name", ""),
        "duration_s": analysis.get("duration_s", 0),
        "verdict": "suspicious",
        "confidence": analysis.get("confidence", 0),
        "threshold": analysis.get("threshold", 0.5),
        "flagged_segments": analysis.get("flagged_segments", []),
        "model_reason": analysis.get("reason", ""),
        "created_at": now,
    }

    # Resumen del LLM (o plantilla si falla)
    facts = {
        "verdict": "suspicious",
        "confidence": analysis.get("confidence"),
        "mode": analysis.get("mode"),
        "mode_label": analysis.get("mode_label"),
        "flagged_segments": analysis.get("flagged_segments", []),
        "max_score": analysis.get("max_score"),
        "duration_s": analysis.get("duration_s"),
        "video_name": analysis.get("video_name"),
        "reason": analysis.get("reason"),
    }
    summary = _compose_with_llm_or_fallback(ctx, "analysis_draft_summary", facts)
    draft_data["summary"] = summary

    ctx.log.event("approval_pending", segments=len(draft_data["flagged_segments"]))

    return {"draft": draft_data, "route": "analyze"}


def approval(state: AgentState) -> dict[str, Any]:
    """Pausa hasta que una persona decida. No tiene efectos antes del interrupt."""
    raw = interrupt({"draft": state["draft"]})
    decision = HumanDecision.model_validate(raw)
    ctx = _get_ctx()
    ctx.log.event("human_decision", **decision.model_dump())
    return {"decision": decision.model_dump()}


def after_approval(state: AgentState) -> str:
    """Ruta condicional: approve/correct → register; reject → compose."""
    decision = state.get("decision") or {}
    if decision.get("decision") in ("approve", "correct"):
        return "register"
    return "compose"


def register(state: AgentState) -> dict[str, Any]:
    """Registra el incidente en la bitácora tras aprobación o corrección."""
    ctx = _get_ctx()
    draft = state.get("draft") or {}
    decision = state.get("decision") or {}

    result = run_tool(
        ctx, "register", "register_incident",
        draft=draft,
        decision=decision,
        thread_id=ctx.log.thread_id,
        run_id=ctx.log.run_id,
    )

    if result.ok:
        return {"incident_id": result.data["incident_id"], "route": "analyze"}
    return {"error": {
        "code": result.error.code if result.error else "unknown",
        "user_message": result.error.user_message if result.error else "",
    }}


def after_register(state: AgentState) -> str:
    """Ruta condicional: notify si lo pidió el operador, si no compose."""
    decision = state.get("decision") or {}
    if decision.get("notify") and state.get("incident_id"):
        return "notify"
    return "compose"


def notify(state: AgentState) -> dict[str, Any]:
    """Simula la notificación al supervisor."""
    ctx = _get_ctx()
    incident_id = state.get("incident_id")
    if incident_id is None:
        return {"notified": False}

    result = run_tool(ctx, "notify", "notify_supervisor", incident_id=incident_id)
    return {"notified": result.ok}


def compose(state: AgentState) -> dict[str, Any]:
    """Redacta la respuesta final con el LLM o plantilla de respaldo."""
    ctx = _get_ctx()
    route = state.get("route", "")

    # Determinar la tarea y los facts para el compositor
    task, facts = _compose_task_and_facts(state, route)

    # Intentar redactar con el LLM
    message = _compose_with_llm_or_fallback(ctx, task, facts)

    # Determinar el kind de la respuesta
    if state.get("error"):
        kind = "error"
        error_code = state["error"].get("code")
    else:
        kind = "answer"
        error_code = None

    reply: dict[str, Any] = {
        "kind": kind,
        "message": message,
        "route": route,
    }

    if error_code:
        reply["error_code"] = error_code

    # Agregar datos específicos según la ruta
    if route == "model_info" and state.get("analysis"):
        reply["model_info"] = state["analysis"]
    if route == "history" and state.get("analysis"):
        reply["incidents"] = state["analysis"]
    if route == "analyze" and state.get("analysis"):
        reply["analysis"] = state["analysis"]

    ctx.log.event("reply", kind=kind, message=message[:200],
                  route=route, error_code=error_code)

    # Log de fin de ejecución
    ctx.log.event("run_end",
                  duration_ms=0,  # Se calcula en el service
                  tool_calls=ctx.tool_calls,
                  llm_calls=ctx.llm_calls)

    messages = list(state.get("messages") or [])
    messages.append({"role": "agent", "text": message})

    return {"reply": reply, "messages": messages}


def _compose_task_and_facts(state: AgentState, route: str) -> tuple[str, dict[str, Any]]:
    """Determina la tarea de redacción y los hechos según la ruta."""
    analysis = state.get("analysis")
    error = state.get("error")
    decision = state.get("decision")

    if error:
        return "error", {"message": error.get("user_message", "Error desconocido.")}

    # Después de una decisión humana (approve/correct/reject)
    if decision:
        dec_type = decision.get("decision", "")
        incident_id = state.get("incident_id")
        notified = state.get("notified", False)

        _LABEL_ES = {
            "confirmed": "confirmado",
            "false_alarm": "falsa alarma",
            "unclear": "no concluyente",
        }

        if dec_type == "reject":
            return "after_decision", {"message": "Entendido, descarté el reporte. No se registró nada."}

        if dec_type == "approve":
            msg = f"Listo. Registré el incidente #{incident_id} como confirmado"
            if notified:
                msg += " y avisé al encargado"
            msg += "."
            return "after_decision", {"message": msg}

        if dec_type == "correct":
            label = decision.get("label", "unclear")
            label_es = _LABEL_ES.get(label, label)
            msg = f"Listo. Registré el incidente #{incident_id} como {label_es}"
            note = decision.get("note")
            if note:
                msg += f" con tu nota"
            if notified:
                msg += " y avisé al encargado"
            msg += "."
            return "after_decision", {"message": msg}

    if route == "analyze" and analysis:
        verdict = analysis.get("verdict", "normal")
        return "analysis_normal", {
            "verdict": verdict,
            "mode": analysis.get("mode"),
            "mode_label": analysis.get("mode_label"),
            "duration_s": analysis.get("duration_s"),
            "video_name": analysis.get("video_name"),
            "reason": analysis.get("reason"),
        }

    if route == "history" and analysis:
        return "history", analysis

    if route == "model_info" and analysis:
        return "model_info", analysis

    return "error", {"message": "No hay datos para componer la respuesta."}


# Plantillas de respaldo por tarea (§9)
_FALLBACK_TEMPLATES: dict[str, str] = {
    "analysis_normal": (
        "El video fue analizado en modo {mode_label}. "
        "No se detectó comportamiento sospechoso. "
        "El resultado requiere revisión humana."
    ),
    "analysis_draft_summary": (
        "Se detectaron {n_segments} tramo(s) señalado(s) para revisión "
        "en el video ({duration_s:.1f} s, modo {mode_label}). "
        "Puntuación máxima: {max_score:.2f}. "
        "El resultado requiere revisión humana."
    ),
    "history": "Se encontraron {total} incidente(s) en el período ({period}).",
    "model_info": "Información del modelo obtenida.",
    "error": "{message}",
    "after_decision": "{message}",
}


def _compose_with_llm_or_fallback(ctx: AgentContext, task: str, facts: dict[str, Any]) -> str:
    """Intenta redactar con el LLM; si falla, usa la plantilla."""
    # after_decision y error usan plantilla directamente (§9)
    if task in ("after_decision", "error"):
        return _apply_fallback(task, facts)

    try:
        text = ctx.deps.llm.compose(task, facts)
        ctx.llm_calls += 1
        return text
    except (LLMUnavailable, Exception):
        ctx.log.event("llm_fallback", task=task, reason="compose falló, usando plantilla")
        return _apply_fallback(task, facts)


def _apply_fallback(task: str, facts: dict[str, Any]) -> str:
    """Aplica la plantilla de respaldo con los hechos disponibles."""
    template = _FALLBACK_TEMPLATES.get(task, "{message}")

    # Preparar valores para el template
    values = dict(facts)
    values.setdefault("mode_label", values.get("mode", "desconocido"))
    values.setdefault("n_segments", len(values.get("flagged_segments", [])))
    values.setdefault("max_score", 0)
    values.setdefault("duration_s", 0)
    values.setdefault("total", 0)
    values.setdefault("period", "")
    values.setdefault("message", "Error desconocido.")

    try:
        return template.format(**values)
    except (KeyError, ValueError):
        return values.get("message", "Ocurrió un error inesperado.")


# --- Construcción del grafo -------------------------------------------------


def build_graph(checkpointer: Checkpointer | None = None):
    """Construye y compila el grafo del agente.

    Args:
        checkpointer: persistencia de estado (SqliteSaver o MemorySaver).

    Returns:
        Grafo compilado listo para invoke().
    """
    graph = StateGraph(AgentState, context_schema=AgentContext)

    # Nodos
    graph.add_node("start_turn", start_turn)
    graph.add_node("router", router)
    graph.add_node("ask_info", ask_info)
    graph.add_node("out_of_scope", out_of_scope)
    graph.add_node("help", help_node)
    graph.add_node("model_info", model_info)
    graph.add_node("history", history)
    graph.add_node("analyze", analyze)
    graph.add_node("prepare_draft", prepare_draft)
    graph.add_node("approval", approval)
    graph.add_node("register", register)
    graph.add_node("notify", notify)
    graph.add_node("compose", compose)

    # Flujo
    graph.set_entry_point("start_turn")
    graph.add_edge("start_turn", "router")

    graph.add_conditional_edges("router", choose_route, {
        "ask_info": "ask_info",
        "out_of_scope": "out_of_scope",
        "help": "help",
        "model_info": "model_info",
        "history": "history",
        "analyze": "analyze",
        "compose": "compose",
    })

    # Nodos terminales (sin compose)
    graph.add_edge("ask_info", END)
    graph.add_edge("out_of_scope", END)
    graph.add_edge("help", END)

    # Nodos que van a compose
    graph.add_edge("model_info", "compose")
    graph.add_edge("history", "compose")

    # analyze → suspicious → borrador → aprobación; normal/error → compose
    graph.add_conditional_edges("analyze", after_analyze, {
        "prepare_draft": "prepare_draft",
        "compose": "compose",
    })

    graph.add_edge("prepare_draft", "approval")

    # approval → approve/correct → register; reject → compose
    graph.add_conditional_edges("approval", after_approval, {
        "register": "register",
        "compose": "compose",
    })

    # register → notify si lo pidió, si no compose
    graph.add_conditional_edges("register", after_register, {
        "notify": "notify",
        "compose": "compose",
    })

    graph.add_edge("notify", "compose")
    graph.add_edge("compose", END)

    return graph.compile(checkpointer=checkpointer)
