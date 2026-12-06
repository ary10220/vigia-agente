"""Errores del agente con códigos y mensajes para el operador.

Cada función de fábrica construye un AgentError con el mensaje de usuario
definido una sola vez aquí (tabla §7.1 del diseño).
"""

from __future__ import annotations

class AgentError(Exception):
    """Error estructurado del agente: código, mensaje visible y detalle técnico.

    Hereda de Exception para poder lanzarse y capturarse en el flujo
    normal de Python (el cliente HTTP lo lanza, las herramientas lo capturan).
    """

    def __init__(self, code: str, user_message: str, technical_detail: str = "") -> None:
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message
        self.technical_detail = technical_detail

    def __repr__(self) -> str:
        return f"AgentError(code={self.code!r}, user_message={self.user_message!r})"


# --- Fábricas por código (una por fila de la tabla §7.1 y extras) -----------


def api_down(detail: str = "") -> AgentError:
    """La API de Vigía no responde (conexión rechazada)."""
    return AgentError(
        code="api_down",
        user_message=(
            "El servicio de análisis de Vigía no responde. "
            "Revisa que esté encendido y escribe «intenta de nuevo». "
            "No se registró nada."
        ),
        technical_detail=detail,
    )


def api_timeout(detail: str = "") -> AgentError:
    """El análisis tardó más de 180 s."""
    return AgentError(
        code="api_timeout",
        user_message=(
            "El análisis tardó demasiado. "
            "Prueba con un video más corto (hasta 2 minutos)."
        ),
        technical_detail=detail,
    )


def invalid_input(api_detail: str) -> AgentError:
    """La API rechazó el video (400 / 413)."""
    return AgentError(
        code="invalid_input",
        user_message=f"Vigía rechazó el video: {api_detail}.",
        technical_detail=api_detail,
    )


def mode_unavailable(label: str, api_detail: str) -> AgentError:
    """El modo solicitado no está disponible (503)."""
    return AgentError(
        code="mode_unavailable",
        user_message=(
            f"El modo {label} no está disponible ahora: {api_detail}. "
            "Puedes probar otro modo."
        ),
        technical_detail=api_detail,
    )


def api_error(detail: str = "") -> AgentError:
    """Error interno de la API (otro 5xx)."""
    return AgentError(
        code="api_error",
        user_message=(
            "Vigía tuvo un error interno al analizar. "
            "Intenta de nuevo en un momento."
        ),
        technical_detail=detail,
    )


def tool_not_allowed(tool: str, route: str) -> AgentError:
    """La herramienta no está en la lista blanca de la ruta actual."""
    return AgentError(
        code="tool_not_allowed",
        user_message=f"La herramienta «{tool}» no está permitida en esta acción.",
        technical_detail=f"{tool} no está en ROUTE_TOOLS[{route}]",
    )


def tool_limit(max_calls: int) -> AgentError:
    """Se alcanzó el límite de llamadas a herramientas por turno."""
    return AgentError(
        code="tool_limit",
        user_message=(
            "Se alcanzó el límite de operaciones por turno. "
            "Envía otro mensaje para continuar."
        ),
        technical_detail=f"tool_calls >= {max_calls}",
    )


def llm_unavailable(detail: str = "") -> AgentError:
    """El LLM no respondió o su respuesta no valida."""
    return AgentError(
        code="llm_unavailable",
        user_message=(
            "El asistente de texto no está disponible en este momento. "
            "Puedes intentar de nuevo."
        ),
        technical_detail=detail,
    )


def upload_not_found(upload_id: str) -> AgentError:
    """El upload_id no existe en el almacén."""
    return AgentError(
        code="upload_not_found",
        user_message="No se encontró el video indicado. Puede que ya se haya procesado.",
        technical_detail=f"upload_id={upload_id} no existe",
    )


class PendingApproval(Exception):
    """Un hilo tiene un borrador esperando decisión del operador (409)."""

    def __init__(self) -> None:
        super().__init__(
            "Hay un reporte esperando tu decisión. "
            "Apruébalo, corrígelo o recházalo antes de continuar."
        )


class NoPendingApproval(Exception):
    """Se intentó decidir en un hilo que no está pausado (409)."""

    def __init__(self) -> None:
        super().__init__(
            "Este hilo no tiene un reporte pendiente de decisión."
        )
