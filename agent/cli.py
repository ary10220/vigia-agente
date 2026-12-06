"""Consola interactiva del agente para pruebas desde la terminal.

Uso:
    python -m agent.cli           # con Gemini real
    python -m agent.cli --fake    # con FakeModel (sin clave ni internet)
    python -m agent.cli --hilo <id>  # retoma un hilo existente

Comandos:
    /video <ruta> <texto>   envía un mensaje con video adjunto
    /aprobar [--avisar]     aprueba el borrador pendiente
    /corregir <etiqueta> "nota"  corrige el borrador
    /rechazar               rechaza el borrador
    /nuevo                  inicia un hilo nuevo
    /salir                  termina la sesión
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from agent.config import load_settings
from agent.errors import NoPendingApproval, PendingApproval
from agent.incidents import IncidentStore
from agent.llm import FakeModel, GeminiModel
from agent.schemas import HumanDecision
from agent.service import AgentService, make_sqlite_checkpointer
from agent.state import Deps
from agent.uploads import UploadStore
from agent.vigia_client import VigiaClient


def _build_deps(fake: bool = False) -> Deps:
    """Construye las dependencias del agente."""
    settings = load_settings()

    vigia = VigiaClient(settings)
    uploads = UploadStore(settings.agent_data_dir / "uploads")
    incidents = IncidentStore(settings.agent_data_dir / "incidents.db")

    if fake:
        llm = FakeModel()
    else:
        llm = GeminiModel(settings)

    return Deps(
        settings=settings,
        vigia=vigia,
        uploads=uploads,
        incidents=incidents,
        llm=llm,
    )


def _print_reply(reply) -> None:
    """Muestra la respuesta del agente en la consola."""
    print(f"\n  [{reply.kind}] ruta={reply.route}")
    print(f"  {reply.message}")
    if reply.analysis:
        print(f"  análisis: {reply.analysis}")
    if reply.draft:
        print(f"  borrador: tramos={len(reply.draft.flagged_segments)}")
    if reply.incident_id:
        print(f"  incidente: #{reply.incident_id}")
    if reply.incidents:
        print(f"  incidentes: {reply.incidents}")
    if reply.model_info:
        print(f"  modelo: {reply.model_info}")
    if reply.error_code:
        print(f"  error: {reply.error_code}")
    print(f"  log: {reply.run_id}")
    print()


def _handle_decision(service: AgentService, thread_id: str, line: str) -> bool:
    """Procesa comandos de decisión (/aprobar, /corregir, /rechazar).

    Returns:
        True si el comando fue reconocido (aunque falle), False si no.
    """
    if line.startswith("/aprobar"):
        notify = "--avisar" in line
        try:
            decision = HumanDecision(decision="approve", notify=notify)
            reply = service.decide(thread_id, decision)
            _print_reply(reply)
        except NoPendingApproval as exc:
            print(f"\n  {exc}\n")
        return True

    if line.startswith("/corregir"):
        # /corregir <etiqueta> "nota opcional"
        parts = line[9:].strip().split(maxsplit=1)
        if not parts:
            print('  Uso: /corregir <confirmed|false_alarm|unclear> "nota"\n')
            return True

        label = parts[0]
        if label not in ("confirmed", "false_alarm", "unclear"):
            print(f"  Etiqueta inválida: {label}. Usar: confirmed, false_alarm, unclear\n")
            return True

        note = parts[1].strip('"\'') if len(parts) > 1 else None
        notify = "--avisar" in line
        try:
            decision = HumanDecision(decision="correct", label=label, note=note, notify=notify)
            reply = service.decide(thread_id, decision)
            _print_reply(reply)
        except NoPendingApproval as exc:
            print(f"\n  {exc}\n")
        return True

    if line.startswith("/rechazar"):
        try:
            decision = HumanDecision(decision="reject")
            reply = service.decide(thread_id, decision)
            _print_reply(reply)
        except NoPendingApproval as exc:
            print(f"\n  {exc}\n")
        return True

    return False


def main() -> None:
    """Bucle principal de la consola interactiva."""
    parser = argparse.ArgumentParser(description="Vigía Asistente — consola")
    parser.add_argument("--fake", action="store_true",
                        help="Usar FakeModel en vez de Gemini (sin internet)")
    parser.add_argument("--hilo", type=str, default=None,
                        help="Retomar un hilo existente por su thread_id")
    args = parser.parse_args()

    deps = _build_deps(fake=args.fake)
    checkpointer = make_sqlite_checkpointer(deps.settings.agent_data_dir)
    service = AgentService(deps, checkpointer=checkpointer)
    thread_id = args.hilo or os.urandom(16).hex()

    mode_label = "FakeModel" if args.fake else deps.llm.name
    print(f"Vigía Asistente ({mode_label}) · hilo {thread_id[:8]}…")
    print("Escribe un mensaje, /video, /aprobar, /corregir, /rechazar, /nuevo o /salir.\n")

    # Si retomamos un hilo pausado, avisar
    if args.hilo and service.is_paused(thread_id):
        draft = service.get_pending_draft(thread_id)
        if draft:
            print("  ⏸ Hay un borrador pendiente de decisión.")
            print(f"  Resumen: {draft.get('summary', '(sin resumen)')}")
            print("  Usa /aprobar, /corregir o /rechazar.\n")

    while True:
        try:
            line = input("tú> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n¡Hasta luego!")
            break

        if not line:
            continue

        if line == "/salir":
            print("¡Hasta luego!")
            break

        if line == "/nuevo":
            thread_id = os.urandom(16).hex()
            print(f"Nuevo hilo: {thread_id[:8]}…\n")
            continue

        # Comandos de decisión
        if _handle_decision(service, thread_id, line):
            continue

        upload_id = None
        text = line

        if line.startswith("/video "):
            parts = line[7:].strip().split(maxsplit=1)
            if not parts:
                print("Uso: /video <ruta_del_video> <texto>\n")
                continue
            video_path = Path(parts[0])
            text = parts[1] if len(parts) > 1 else "Revisa este video"

            if not video_path.is_file():
                print(f"No encontré el archivo: {video_path}\n")
                continue

            with open(video_path, "rb") as f:
                upload = deps.uploads.save(video_path.name, f)
            upload_id = upload.upload_id
            print(f"  Video guardado: {upload.upload_id} ({upload.size} bytes)")

        try:
            reply = service.send_message(
                thread_id=thread_id,
                text=text,
                upload_id=upload_id,
            )
            _print_reply(reply)
        except PendingApproval as exc:
            print(f"\n  {exc}")
            print("  Usa /aprobar, /corregir o /rechazar.\n")


if __name__ == "__main__":
    main()
