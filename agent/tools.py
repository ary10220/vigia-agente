"""Herramientas del agente con lista blanca, límite y registro.

Cada herramienta devuelve ToolResult. Se invocan siempre por run_tool(),
que valida permisos, cuenta llamadas y registra en el log JSONL.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from agent import errors
from agent.errors import AgentError
from agent.state import AgentContext

# Umbral mínimo de clips de test para considerar concluyente (§7.2)
MIN_TEST_CLIPS = 30


@dataclass
class ToolResult:
    """Resultado de una herramienta: éxito con datos o fallo con error."""

    ok: bool
    data: dict[str, Any] | None = None
    error: AgentError | None = None


# Lista blanca: cada ruta solo puede usar sus herramientas (§7)
ROUTE_TOOLS: dict[str, set[str]] = {
    "analyze": {"analyze_video"},
    "model_info": {"get_model_info"},
    "history": {"query_incidents"},
    "register": {"register_incident"},
    "notify": {"notify_supervisor"},
}


def flagged_segments(
    timeline: list[dict[str, Any]], threshold: float
) -> list[dict[str, Any]]:
    """Une tramos consecutivos con score >= threshold.

    Recorre la línea de tiempo y agrupa tramos adyacentes cuyo score
    supere el umbral en segmentos con start, end y max_score.

    Args:
        timeline: lista de tramos [{start, end, score}] ordenados.
        threshold: umbral mínimo de score.

    Returns:
        Lista de segmentos señalados [{start, end, max_score}].
    """
    segments: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for seg in timeline:
        if seg["score"] >= threshold:
            if current is None:
                current = {
                    "start": seg["start"],
                    "end": seg["end"],
                    "max_score": seg["score"],
                }
            else:
                current["end"] = seg["end"]
                current["max_score"] = max(current["max_score"], seg["score"])
        else:
            if current is not None:
                segments.append(current)
                current = None

    if current is not None:
        segments.append(current)

    return segments


# --- Las 5 herramientas (§7.1 – §7.5) --------------------------------------


def analyze_video(
    ctx: AgentContext,
    *,
    upload_id: str,
    mode: str,
    threshold: float | None = None,
) -> ToolResult:
    """Envía un video a la API de Vigía y devuelve el resultado.

    Valida que el upload exista y el modo sea válido. Si el análisis
    sale bien, borra el video (privacidad, D12). Si falla, lo conserva
    para reintentar.

    Args:
        ctx: contexto de ejecución con dependencias y log.
        upload_id: identificador del video subido.
        mode: modo de inferencia (peleas, interior, exterior).
        threshold: umbral de confianza (0–1), None para default.

    Returns:
        ToolResult con el veredicto, confianza, tramos señalados, etc.
    """
    # Validar upload_id
    upload = ctx.deps.uploads.get(upload_id)
    if upload is None:
        return ToolResult(ok=False, error=errors.upload_not_found(upload_id))

    # Validar modo
    valid_modes = {"peleas", "interior", "exterior"}
    if mode not in valid_modes:
        return ToolResult(
            ok=False,
            error=AgentError(
                code="invalid_input",
                user_message=f"Modo desconocido: {mode}. Usar: {', '.join(sorted(valid_modes))}.",
            ),
        )

    # Validar threshold
    if threshold is not None and not (0 <= threshold <= 1):
        return ToolResult(
            ok=False,
            error=AgentError(
                code="invalid_input",
                user_message="El umbral debe estar entre 0 y 1.",
            ),
        )

    # Llamar a la API
    try:
        result = ctx.deps.vigia.predict(
            path=upload.path,
            filename=upload.filename,
            mode=mode,
            threshold=threshold,
        )
    except AgentError as exc:
        return ToolResult(ok=False, error=exc)

    # Calcular tramos señalados
    tl = result.get("timeline", result.get("segments", []))
    th = result.get("threshold", threshold or 0.5)
    flagged = flagged_segments(
        [{"start": s["start"], "end": s["end"], "score": s["score"]} for s in tl],
        th,
    )

    # Determinar veredicto y confianza
    scores = [s["score"] for s in tl] if tl else [0.0]
    max_score = max(scores)
    verdict = result.get("verdict", "normal")
    confidence = result.get("confidence", max_score)

    # Borrar video solo si el análisis salió bien (D12)
    ctx.deps.uploads.delete(upload_id)

    # Extraer datos del video
    video_info = result.get("video", {})

    data = {
        "verdict": verdict,
        "confidence": confidence,
        "mode": mode,
        "mode_label": result.get("mode", mode),
        "model": result.get("model", ""),
        "reason": result.get("reason", ""),
        "threshold": th,
        "segment_seconds": result.get("segment_seconds", 0),
        "duration_s": video_info.get("duration_s", result.get("video_duration", 0)),
        "video_name": video_info.get("name", upload.filename),
        "video_id": result.get("video_id", ""),
        "max_score": max_score,
        "flagged_segments": flagged,
        "timeline": [{"start": s["start"], "end": s["end"], "score": s["score"]} for s in tl],
    }

    return ToolResult(ok=True, data=data)


def get_model_info(ctx: AgentContext, *, mode: str | None = None) -> ToolResult:
    """Consulta modos disponibles y métricas de test.

    Marca como inconcluyente si n_test < MIN_TEST_CLIPS (misma regla
    que el frontend).

    Args:
        ctx: contexto de ejecución.
        mode: modo específico a consultar (None = todos).

    Returns:
        ToolResult con información de cada modo.
    """
    try:
        modes_list = ctx.deps.vigia.modes()
    except AgentError as exc:
        return ToolResult(ok=False, error=exc)

    result_modes: list[dict[str, Any]] = []

    for m in modes_list:
        mode_id = m.get("id", "")

        # Si se pidió un modo específico, saltar los demás
        if mode is not None and mode_id != mode:
            continue

        entry: dict[str, Any] = {
            "id": mode_id,
            "label": m.get("label", ""),
            "available": m.get("available", False),
            "detail": m.get("detail", ""),
            "reason": m.get("reason", ""),
        }

        # Obtener métricas si el modo está disponible
        if m.get("available"):
            try:
                metrics_name = m.get("metrics", mode_id)
                metrics = ctx.deps.vigia.metrics(metrics_name)
                final = metrics.get("final", {})

                # Contar clips de test desde la matriz de confusión
                cm = final.get("confusion_matrix", [])
                n_test = sum(sum(row) for row in cm) if cm else 0

                entry["n_test"] = n_test
                entry["inconclusive"] = n_test < MIN_TEST_CLIPS

                # Solo mostrar exactitud si es concluyente
                if n_test >= MIN_TEST_CLIPS:
                    entry["accuracy"] = final.get("accuracy")
                    entry["f1_macro"] = final.get("f1_macro")
                    entry["recall_per_class"] = final.get("recall_per_class")
                    # Falsas alarmas: predicciones positivas incorrectas
                    if cm and len(cm) >= 2:
                        entry["false_alerts"] = cm[0][1] if len(cm[0]) >= 2 else 0
            except AgentError:
                entry["n_test"] = 0
                entry["inconclusive"] = True

        result_modes.append(entry)

    return ToolResult(ok=True, data={"modes": result_modes})


def query_incidents(
    ctx: AgentContext, *, period: str = "week", camera: str | None = None
) -> ToolResult:
    """Consulta la bitácora de incidentes por período.

    Args:
        ctx: contexto de ejecución.
        period: today, yesterday, week, month o all.
        camera: filtrar por cámara (opcional).

    Returns:
        ToolResult con conteos, desglose y los 5 más recientes.
    """
    result = ctx.deps.incidents.query(period=period, camera=camera)
    return ToolResult(ok=True, data=result)


def register_incident(
    ctx: AgentContext,
    *,
    draft: dict[str, Any],
    decision: dict[str, Any],
    thread_id: str,
    run_id: str,
) -> ToolResult:
    """Registra un incidente aprobado o corregido en la bitácora.

    Args:
        ctx: contexto de ejecución.
        draft: borrador con los datos del análisis.
        decision: decisión del operador (approve/correct + label + nota).
        thread_id: hilo de conversación.
        run_id: ejecución que lo produjo.

    Returns:
        ToolResult con el incident_id.
    """
    # La decisión approve usa label=confirmed por defecto
    dec_type = decision.get("decision", "approve")
    label = decision.get("label", "confirmed") if dec_type == "correct" else "confirmed"
    summary = decision.get("summary") or draft.get("summary", "")

    incident_id = ctx.deps.incidents.add_incident(
        thread_id=thread_id,
        run_id=run_id,
        camera=draft.get("camera"),
        mode=draft.get("mode", ""),
        video_name=draft.get("video_name", ""),
        model_verdict=draft.get("verdict", "suspicious"),
        confidence=draft.get("confidence", 0),
        threshold=draft.get("threshold", 0.5),
        flagged_segments=draft.get("flagged_segments", []),
        label=label,
        decision=dec_type,
        summary=summary,
        operator_note=decision.get("note"),
        notified=decision.get("notify", False),
    )

    return ToolResult(ok=True, data={"incident_id": incident_id})


def notify_supervisor(ctx: AgentContext, *, incident_id: int) -> ToolResult:
    """Notifica al supervisor por correo o, si SMTP no está configurado, simula.

    Si en .env están definidos SMTP_USER, SMTP_PASSWORD y SMTP_TO, envía un
    correo por SMTP (Gmail por defecto, STARTTLS). Si falta cualquiera, o si
    el envío falla, cae en el comportamiento simulado de D09: solo registra
    en la bitácora lo que se habría enviado.

    Args:
        ctx: contexto de ejecución.
        incident_id: id del incidente a notificar.

    Returns:
        ToolResult con notification_id y channel ('smtp' o 'simulado').
    """
    s = ctx.deps.settings
    message = (
        f"[Vigía Asistente] Incidente #{incident_id} registrado "
        f"y pendiente de revisión por el supervisor."
    )

    # Si falta algo de SMTP, queda simulado como antes (D09).
    smtp_ready = bool(s.smtp_user and s.smtp_password and s.smtp_to)
    channel = "simulado"

    if smtp_ready:
        try:
            _send_email_smtp(s, subject=f"Vigía — incidente #{incident_id}", body=message)
            channel = "smtp"
            ctx.log.event("notify_sent", incident_id=incident_id,
                          channel="smtp", to=s.smtp_to)
        except Exception as exc:
            # Fallback: registramos el error y seguimos en 'simulado' para no
            # romper el flujo de aprobación por un fallo de correo.
            ctx.log.event("notify_smtp_failed", incident_id=incident_id,
                          technical_detail=str(exc)[:200])

    notification_id = ctx.deps.incidents.add_notification(
        incident_id=incident_id,
        message=message,
        channel=channel,
    )
    return ToolResult(ok=True, data={
        "notification_id": notification_id,
        "channel": channel,
    })


def _send_email_smtp(settings: Any, *, subject: str, body: str) -> None:
    """Envía un correo por SMTP (Gmail por defecto, STARTTLS en 587).

    Usa smtplib de la stdlib, sin dependencias extra. Los credenciales y el
    destinatario vienen del .env (SMTP_USER, SMTP_PASSWORD, SMTP_TO).
    """
    import smtplib
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = settings.smtp_to
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


# --- Despachador con lista blanca, límite y log ----------------------------

# Mapa de nombres a funciones
_TOOL_FUNCS: dict[str, Any] = {
    "analyze_video": analyze_video,
    "get_model_info": get_model_info,
    "query_incidents": query_incidents,
    "register_incident": register_incident,
    "notify_supervisor": notify_supervisor,
}


def run_tool(
    ctx: AgentContext, route: str, name: str, **kwargs: Any
) -> ToolResult:
    """Ejecuta una herramienta validando permisos y contando llamadas.

    1. Rechaza si la herramienta no está en ROUTE_TOOLS[route].
    2. Rechaza si se alcanzó el límite de llamadas por turno.
    3. Registra tool_call en el log, ejecuta, registra tool_result.

    Args:
        ctx: contexto de ejecución.
        route: ruta actual del grafo (analyze, model_info, etc.).
        name: nombre de la herramienta.
        **kwargs: argumentos de la herramienta.

    Returns:
        ToolResult con el resultado o el error.
    """
    # 1. Lista blanca
    allowed = ROUTE_TOOLS.get(route, set())
    if name not in allowed:
        err = errors.tool_not_allowed(name, route)
        ctx.log.event("tool_rejected", tool=name, route=route, code=err.code)
        return ToolResult(ok=False, error=err)

    # 2. Límite de llamadas
    if ctx.tool_calls >= ctx.deps.settings.max_tool_calls:
        err = errors.tool_limit(ctx.deps.settings.max_tool_calls)
        ctx.log.event("tool_rejected", tool=name, code=err.code)
        return ToolResult(ok=False, error=err)

    # 3. Registrar y ejecutar
    # Sanitizar kwargs para el log (sin rutas absolutas ni bytes)
    ctx.log.event("tool_call", tool=name, args=kwargs)

    start = time.monotonic()
    func = _TOOL_FUNCS.get(name)
    if func is None:
        err = errors.tool_not_allowed(name, route)
        return ToolResult(ok=False, error=err)

    result: ToolResult = func(ctx, **kwargs)
    duration_ms = round((time.monotonic() - start) * 1000)

    # Registrar resultado
    log_data: dict[str, Any] = {
        "tool": name,
        "ok": result.ok,
        "duration_ms": duration_ms,
    }
    if result.ok and result.data:
        # Resumen sin datos pesados
        summary_keys = {"verdict", "incident_id", "notification_id", "total", "period"}
        log_data["summary"] = {
            k: v for k, v in result.data.items() if k in summary_keys
        }
    if not result.ok and result.error:
        log_data["error_code"] = result.error.code

    ctx.log.event("tool_result", **log_data)
    ctx.tool_calls += 1

    return result
