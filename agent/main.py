"""Servicio FastAPI del agente Vigía Asistente en el puerto 8001.

Endpoints: /agente/mensaje (multipart), /agente/decision (JSON),
/agente/incidentes, /agente/pendiente, /agente/salud.
Errores de validación como 400 con detail en español (no 422).
"""

from __future__ import annotations

import os
import re
from typing import Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agent.config import Settings, load_settings
from agent.errors import NoPendingApproval, PendingApproval
from agent.incidents import IncidentStore
from agent.llm import FakeModel, GeminiModel
from agent.schemas import HumanDecision
from agent.service import AgentService, make_sqlite_checkpointer
from agent.state import Deps
from agent.uploads import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, UploadStore
from agent.vigia_client import VigiaClient

_HEX32 = re.compile(r"^[0-9a-f]{32}$")


def create_app(
    settings: Settings | None = None,
    deps: Deps | None = None,
) -> FastAPI:
    """Crea la app FastAPI del agente con dependencias inyectables.

    Args:
        settings: configuración; si no se pasa, se lee de .env.
        deps: dependencias; si no se pasan, se crean con settings.
    """
    if settings is None:
        settings = load_settings()

    if deps is None:
        vigia = VigiaClient(settings)
        uploads = UploadStore(settings.agent_data_dir / "uploads")
        incidents = IncidentStore(settings.agent_data_dir / "incidents.db")
        # Elegir LLM según la clave
        if settings.google_api_key and settings.gemini_model:
            llm: Any = GeminiModel(settings)
        else:
            llm = FakeModel()
        deps = Deps(
            settings=settings,
            vigia=vigia,
            uploads=uploads,
            incidents=incidents,
            llm=llm,
        )

    checkpointer = make_sqlite_checkpointer(settings.agent_data_dir)
    service = AgentService(deps, checkpointer=checkpointer)

    application = FastAPI(title="Vigía Asistente", version="0.1.0")

    # CORS para el frontend de desarrollo
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Convertir errores de validación de FastAPI a 400 con detail en español
    @application.exception_handler(RequestValidationError)
    async def _validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Convierte 422 de Pydantic/FastAPI en 400 con detalle legible."""
        msgs = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err.get("loc", []))
            msgs.append(f"{field}: {err.get('msg', 'inválido')}")
        return JSONResponse(status_code=400, content={"detail": "; ".join(msgs)})

    # --- Endpoints -----------------------------------------------------------

    @application.post("/agente/mensaje")
    async def post_mensaje(
        text: str = Form(""),
        thread_id: str = Form(""),
        video: UploadFile | None = File(None),
    ) -> JSONResponse:
        """Envía un mensaje al agente, opcionalmente con video adjunto."""
        # Validar texto
        if not text or not text.strip():
            return JSONResponse(
                status_code=400,
                content={"detail": "El texto del mensaje no puede estar vacío."},
            )
        if len(text) > 1000:
            return JSONResponse(
                status_code=400,
                content={"detail": "El texto no puede superar los 1000 caracteres."},
            )

        # Validar thread_id
        if thread_id:
            if not _HEX32.match(thread_id):
                return JSONResponse(
                    status_code=400,
                    content={"detail": "thread_id debe ser 32 caracteres hexadecimales."},
                )
        else:
            thread_id = os.urandom(16).hex()

        # Guardia 409: si el hilo está pausado, rechazar antes de guardar video
        try:
            if service.is_paused(thread_id):
                raise PendingApproval()
        except PendingApproval:
            return JSONResponse(
                status_code=409,
                content={"detail": str(PendingApproval())},
            )

        # Guardar video si viene
        upload_id: str | None = None
        if video and video.filename:
            ext = os.path.splitext(video.filename)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                return JSONResponse(
                    status_code=400,
                    content={
                        "detail": (
                            f"Extensión no permitida: {ext}. "
                            f"Usar: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
                        )
                    },
                )
            try:
                upload = deps.uploads.save(video.filename, video.file)
                upload_id = upload.upload_id
            except ValueError as exc:
                # Tamaño excedido
                return JSONResponse(status_code=413, content={"detail": str(exc)})

        reply = service.send_message(
            thread_id=thread_id,
            text=text.strip(),
            upload_id=upload_id,
        )
        return JSONResponse(content=reply.model_dump())

    @application.post("/agente/decision")
    async def post_decision(request: Request) -> JSONResponse:
        """Envía la decisión del operador sobre un borrador pendiente."""
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"detail": "El cuerpo debe ser JSON válido."},
            )

        thread_id = body.get("thread_id", "")
        if not thread_id or not _HEX32.match(str(thread_id)):
            return JSONResponse(
                status_code=400,
                content={"detail": "thread_id debe ser 32 caracteres hexadecimales."},
            )

        # Validar la decisión con Pydantic
        try:
            decision = HumanDecision.model_validate(body)
        except Exception as exc:
            return JSONResponse(
                status_code=400,
                content={"detail": str(exc)},
            )

        # 409 si no hay pausa
        try:
            reply = service.decide(thread_id, decision)
        except NoPendingApproval:
            return JSONResponse(
                status_code=409,
                content={"detail": str(NoPendingApproval())},
            )

        return JSONResponse(content=reply.model_dump())

    @application.get("/agente/incidentes")
    async def get_incidentes(period: str = "week") -> JSONResponse:
        """Consulta incidentes registrados por período."""
        result = deps.incidents.query(period=period)
        return JSONResponse(content=result)

    @application.get("/agente/pendiente")
    async def get_pendiente(thread_id: str = "") -> JSONResponse:
        """Devuelve el borrador pendiente de un hilo pausado."""
        if not thread_id or not _HEX32.match(thread_id):
            return JSONResponse(
                status_code=400,
                content={"detail": "thread_id debe ser 32 caracteres hexadecimales."},
            )

        paused = service.is_paused(thread_id)
        draft = service.get_pending_draft(thread_id) if paused else None

        return JSONResponse(content={"paused": paused, "draft": draft})

    @application.get("/agente/salud")
    async def get_salud() -> JSONResponse:
        """Estado del agente, del LLM y de la API de Vigía."""
        # Verificar API de Vigía
        vigia_status: dict[str, Any] = {"reachable": False, "model_loaded": False}
        try:
            health = deps.vigia.health()
            vigia_status["reachable"] = True
            vigia_status["model_loaded"] = health.get("model_loaded", False)
        except Exception:
            pass

        return JSONResponse(content={
            "agent": "ok",
            "llm_configured": bool(
                settings.google_api_key and settings.gemini_model
            ),
            "llm_model": settings.gemini_model or "(no configurado)",
            "vigia_api": vigia_status,
        })

    return application


app = create_app()
