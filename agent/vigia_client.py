"""Cliente HTTP de la API de Vigía (primer parcial).

Envuelve httpx.Client con timeouts configurables y convierte toda
excepción de red en AgentError, para que el resto del agente nunca
vea excepciones de httpx.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from agent.config import Settings
from agent import errors


class VigiaClient:
    """Abstrae las llamadas a la API de predicción original.

    Args:
        settings: configuración con URL y timeouts.
        transport: transporte personalizado para tests (MockTransport).
    """

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        timeout = httpx.Timeout(
            connect=settings.api_connect_timeout,
            read=settings.api_read_timeout,
            write=60.0,
            pool=5.0,
        )
        kwargs: dict[str, Any] = {
            "base_url": settings.vigia_api_url,
            "timeout": timeout,
        }
        if transport is not None:
            kwargs["transport"] = transport
        self._client = httpx.Client(**kwargs)

    # -- Métodos públicos ----------------------------------------------------

    def health(self) -> dict[str, Any]:
        """GET /health — estado de la API y del modelo cargado."""
        return self._get("/health")

    def modes(self) -> list[dict[str, Any]]:
        """GET /modes — modos de inferencia disponibles."""
        resp = self._get("/modes")
        # /modes devuelve una lista directamente
        return resp if isinstance(resp, list) else []

    def metrics(self, model: str) -> dict[str, Any]:
        """GET /metrics?model=<model> — métricas de test de un modelo.

        Args:
            model: nombre del modelo o id del modo (peleas, interior, exterior).
        """
        return self._get("/metrics", params={"model": model})

    def predict(
        self,
        path: Path,
        filename: str,
        mode: str = "peleas",
        threshold: float | None = None,
    ) -> dict[str, Any]:
        """POST /predict — envía un video y recibe la predicción.

        Args:
            path: ruta al archivo de video en disco.
            filename: nombre original del archivo (para el multipart).
            mode: modo de inferencia (peleas, interior, exterior).
            threshold: umbral de confianza, None para usar el default.

        Returns:
            Diccionario con la respuesta de la API (PredictResponse).
        """
        # Preparar campos del formulario multipart
        data: dict[str, str] = {"mode": mode}
        if threshold is not None:
            data["threshold"] = str(threshold)

        with open(path, "rb") as video_file:
            files = {"file": (filename, video_file, "application/octet-stream")}
            return self._post("/predict", data=data, files=files)

    # -- Internos ------------------------------------------------------------

    def _get(self, url: str, **kwargs: Any) -> Any:
        """GET genérico con manejo de errores."""
        try:
            resp = self._client.get(url, **kwargs)
        except httpx.ConnectError as exc:
            raise errors.api_down(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise errors.api_timeout(str(exc)) from exc

        return self._handle_response(resp)

    def _post(self, url: str, **kwargs: Any) -> Any:
        """POST genérico con manejo de errores."""
        try:
            resp = self._client.post(url, **kwargs)
        except httpx.ConnectError as exc:
            raise errors.api_down(str(exc)) from exc
        except httpx.TimeoutException as exc:
            raise errors.api_timeout(str(exc)) from exc

        return self._handle_response(resp)

    def _handle_response(self, resp: httpx.Response) -> Any:
        """Convierte códigos HTTP de error en AgentError.

        La API devuelve {"detail": "..."} en los errores, así que
        extraemos ese campo para el mensaje.
        """
        if resp.is_success:
            return resp.json()

        # Extraer el detalle que devuelve FastAPI
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text

        if resp.status_code in (400, 413):
            raise errors.invalid_input(str(detail))
        if resp.status_code == 503:
            # Intentar extraer la etiqueta del modo del detalle
            raise errors.mode_unavailable("solicitado", str(detail))
        if resp.status_code >= 500:
            raise errors.api_error(str(detail))

        # Cualquier otro código inesperado
        raise errors.api_error(f"HTTP {resp.status_code}: {detail}")

    def close(self) -> None:
        """Cierra el cliente HTTP."""
        self._client.close()
