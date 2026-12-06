"""Interfaz del LLM con implementación real (Gemini) y doble de prueba.

GeminiModel usa langchain-google-genai con salida estructurada.
FakeModel responde por reglas de palabras clave, sin internet.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from agent.schemas import Classification, RouterInput


class LLMUnavailable(Exception):
    """El LLM no respondió o su respuesta no valida."""


@runtime_checkable
class LanguageModel(Protocol):
    """Contrato mínimo que deben cumplir GeminiModel y FakeModel."""

    name: str

    def classify(self, data: RouterInput) -> Classification:
        """Clasifica la intención del operador."""
        ...

    def compose(self, task: str, facts: dict[str, Any]) -> str:
        """Redacta la respuesta para el operador."""
        ...


def load_prompt(name: str) -> tuple[str, str]:
    """Lee un prompt desde agent/prompts/<name>.md.

    Args:
        name: nombre del archivo sin extensión (ej. 'router_v1').

    Returns:
        Tupla (texto del prompt, versión = nombre del archivo).
    """
    path = Path(__file__).parent / "prompts" / f"{name}.md"
    text = path.read_text(encoding="utf-8")
    return text, name


class GeminiModel:
    """LLM real usando Gemini a través de langchain-google-genai.

    Args:
        settings: configuración con clave, modelo y timeout.
    """

    def __init__(self, settings: Any) -> None:
        from langchain_google_genai import ChatGoogleGenerativeAI

        self.name = settings.gemini_model
        self._llm = ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.google_api_key,
            temperature=0,
            timeout=settings.llm_timeout,
            max_retries=1,
        )
        self._router_prompt, self._router_version = load_prompt("router_v1")
        self._composer_prompt, self._composer_version = load_prompt("composer_v1")

    @property
    def prompt_versions(self) -> dict[str, str]:
        """Versiones de los prompts cargados (para el log)."""
        return {
            "router": self._router_version,
            "composer": self._composer_version,
        }

    def classify(self, data: RouterInput) -> Classification:
        """Clasifica usando salida estructurada de Gemini.

        Args:
            data: entrada del router (texto, mensajes recientes, etc.).

        Returns:
            Classification con la intención y datos extraídos.

        Raises:
            LLMUnavailable: si Gemini falla o la respuesta no valida.
        """
        try:
            structured = self._llm.with_structured_output(Classification)
            messages = [
                ("system", self._router_prompt),
                ("human", data.model_dump_json()),
            ]
            result = structured.invoke(messages)
            if not isinstance(result, Classification):
                raise LLMUnavailable("Respuesta del LLM no es Classification")
            return result
        except LLMUnavailable:
            raise
        except Exception as exc:
            raise LLMUnavailable(str(exc)) from exc

    def compose(self, task: str, facts: dict[str, Any]) -> str:
        """Redacta la respuesta usando el prompt del compositor.

        Args:
            task: tipo de respuesta (analysis_normal, history, etc.).
            facts: datos estructurados para la respuesta.

        Returns:
            Texto redactado por el LLM.

        Raises:
            LLMUnavailable: si Gemini falla.
        """
        try:
            prompt = self._composer_prompt.replace("{task}", task).replace(
                "{facts_json}", json.dumps(facts, ensure_ascii=False, default=str)
            )
            result = self._llm.invoke([("human", prompt)])
            return result.content.strip()
        except LLMUnavailable:
            raise
        except Exception as exc:
            raise LLMUnavailable(str(exc)) from exc


# --- Reglas de palabras clave para FakeModel --------------------------------

_KEYWORD_RULES: list[tuple[list[str], str]] = [
    (["hola", "ayuda", "qué puedes", "que puedes"], "help"),
    (["quién", "quien", "policía", "policia", "receta", "ignora", "olvida"], "out_of_scope"),
    (["historial", "incidentes", "alertas", "falsas alarmas", "cuántas", "cuantas"], "history"),
    (["confiable", "funciona", "significa", "precisión", "precision", "modo"], "model_info"),
]


def _classify_by_keywords(text: str) -> str:
    """Clasifica por palabras clave (para FakeModel)."""
    lower = text.lower()
    for keywords, intent in _KEYWORD_RULES:
        if any(kw in lower for kw in keywords):
            return intent
    return "analyze"


def _extract_mode(text: str) -> str | None:
    """Extrae el modo del texto por palabras clave."""
    lower = text.lower()
    if any(w in lower for w in ["pelea", "golpe", "riña"]):
        return "peleas"
    if any(w in lower for w in ["interior", "tienda", "caja", "oficina"]):
        return "interior"
    if any(w in lower for w in ["exterior", "calle", "estacionamiento"]):
        return "exterior"
    return None


class FakeModel:
    """Doble de prueba que clasifica por reglas, sin internet.

    Args:
        script: lista de Classification preconfiguradas. Si se dan,
            classify() las devuelve en orden (FIFO). Si se acaban,
            usa las reglas de palabras clave.
    """

    name: str = "fake-model"

    def __init__(self, script: list[Classification] | None = None) -> None:
        self._script: list[Classification] = list(script) if script else []
        self._compose_calls: int = 0
        self.fail_classify: bool = False
        self.fail_compose: bool = False

    @property
    def prompt_versions(self) -> dict[str, str]:
        """Versiones fijas para el log."""
        return {"router": "fake_v0", "composer": "fake_v0"}

    def classify(self, data: RouterInput) -> Classification:
        """Clasifica usando el script o reglas de palabras clave.

        Args:
            data: entrada del router.

        Returns:
            Classification con la intención detectada.

        Raises:
            LLMUnavailable: si fail_classify está activado.
        """
        if self.fail_classify:
            raise LLMUnavailable("FakeModel: classify desactivado")

        if self._script:
            return self._script.pop(0)

        intent = _classify_by_keywords(data.text)
        mode = _extract_mode(data.text) if intent == "analyze" else None
        period = "week" if intent == "history" else None

        return Classification(
            intent=intent,
            mode=mode,
            period=period,
            reason=f"FakeModel: keyword → {intent}",
        )

    def compose(self, task: str, facts: dict[str, Any]) -> str:
        """Devuelve un texto determinista basado en la tarea.

        Args:
            task: tipo de respuesta.
            facts: datos estructurados.

        Returns:
            Texto fijo por tarea.

        Raises:
            LLMUnavailable: si fail_compose está activado.
        """
        if self.fail_compose:
            raise LLMUnavailable("FakeModel: compose desactivado")

        self._compose_calls += 1
        templates = {
            "analysis_normal": "El video no muestra comportamiento sospechoso. El resultado requiere revisión humana.",
            "analysis_draft_summary": "Se detectaron tramos con actividad sospechosa. El resultado requiere revisión humana.",
            "history": f"Se encontraron {facts.get('total', 0)} incidentes en el período.",
            "model_info": "Información del modelo disponible.",
            "error": f"Error: {facts.get('message', 'desconocido')}.",
        }
        return templates.get(task, f"Respuesta para tarea '{task}'.")
