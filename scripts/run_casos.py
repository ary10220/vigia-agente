"""Corre los 8 casos de prueba contra el sistema real y genera la matriz.

Lee docs/agente/casos.json, verifica sha256 de los videos, levanta un
TestClient por caso (con AGENT_DATA_DIR y AGENT_LOG_DIR temporales y
vacios), compara lo observado con lo esperado, y escribe:
  - docs/agente/evidencias/<id>.jsonl  (copia del log de cada ejecucion)
  - docs/agente/matriz.md             (tabla con los 8 resultados)
  - docs/agente/evidencias/resumen.json (metadatos de la corrida)

Requisitos:
  - API real levantada en el puerto de VIGIA_API_URL (salvo para P6)
  - .env con GOOGLE_API_KEY y GEMINI_MODEL
  - .venv-agente activado
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

# Agregar la raiz del repo al path para importar agent/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Bolivia UTC-4
_BOT = timezone(timedelta(hours=-4))

# Rutas relativas al repo
REPO = Path(__file__).resolve().parent.parent
CASOS_JSON = REPO / "docs" / "agente" / "casos.json"
EVIDENCIAS_DIR = REPO / "docs" / "agente" / "evidencias"
MATRIZ_PATH = REPO / "docs" / "agente" / "matriz.md"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    """Calcula el SHA-256 de un archivo en disco."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def git_short_sha() -> str:
    """Devuelve el SHA corto del commit actual (o 'unknown')."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, cwd=str(REPO),
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def check_api_health(url: str) -> bool:
    """Verifica que la API real responda con model_loaded: true."""
    try:
        resp = httpx.get(f"{url}/health", timeout=5)
        data = resp.json()
        return data.get("model_loaded", False)
    except Exception:
        return False


def read_jsonl_events(log_dir: Path) -> list[dict[str, Any]]:
    """Lee todos los eventos JSONL del directorio de logs.

    Recorre subdirectorios (por fecha) y archivos .jsonl,
    devuelve la lista completa de eventos en orden.
    """
    events: list[dict[str, Any]] = []
    if not log_dir.exists():
        return events
    for day_dir in sorted(log_dir.iterdir()):
        if not day_dir.is_dir():
            continue
        for jsonl_file in sorted(day_dir.glob("*.jsonl")):
            with open(jsonl_file, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        events.append(json.loads(line))
    return events


def extract_tools_from_events(events: list[dict[str, Any]]) -> list[str]:
    """Extrae los nombres de herramientas llamadas desde los eventos."""
    tools: list[str] = []
    for ev in events:
        if ev.get("event") == "tool_call":
            tool = ev.get("data", {}).get("tool", "")
            if tool and tool not in tools:
                tools.append(tool)
    return tools


def extract_route_from_events(events: list[dict[str, Any]]) -> str | None:
    """Extrae la ruta del primer evento 'route' o 'reply'."""
    for ev in events:
        if ev.get("event") == "route":
            return ev.get("data", {}).get("route")
    for ev in events:
        if ev.get("event") == "reply":
            return ev.get("data", {}).get("route")
    return None


# ---------------------------------------------------------------------------
# Ejecucion de un caso
# ---------------------------------------------------------------------------

def run_case(
    case: dict[str, Any],
    videos: dict[str, dict[str, Any]],
    shared_thread: dict[str, str],
    shared_data_dir: Path | None,
    shared_log_dir: Path | None,
    default_api_url: str,
) -> dict[str, Any]:
    """Ejecuta un caso de prueba y devuelve el resultado observado.

    Usa TestClient de FastAPI contra create_app con settings temporales.
    Los casos con continue_thread_of reutilizan el data_dir y log_dir
    del caso padre para mantener el estado (checkpoints + incidentes).

    Args:
        case: definicion del caso desde casos.json.
        videos: mapa de alias a {path, sha256}.
        shared_thread: diccionario de caso_id -> thread_id ya usados.
        shared_data_dir: directorio de datos del caso padre (si aplica).
        shared_log_dir: directorio de logs del caso padre (si aplica).
        default_api_url: URL base de la API real (de .env).

    Returns:
        Diccionario con route, tools, kind, error_code, incident_created,
        incident_label, false_alarm_count, flagged_segments, message,
        evidence_paths.
    """
    from starlette.testclient import TestClient
    from agent.config import load_settings
    from agent.main import create_app

    case_id = case["id"]
    continue_of = case.get("continue_thread_of")

    # Usar directorio compartido si se provee, o crear temporales propios
    if shared_data_dir and shared_log_dir:
        data_dir = shared_data_dir
        log_dir = shared_log_dir
        own_tmp = False
    else:
        data_dir = Path(tempfile.mkdtemp(prefix=f"vigia_caso_{case_id}_data_"))
        log_dir = Path(tempfile.mkdtemp(prefix=f"vigia_caso_{case_id}_logs_"))
        own_tmp = True

    # Sobreescrituras de entorno para el caso
    env_overrides = case.get("env", {})
    api_url = env_overrides.get("VIGIA_API_URL", default_api_url)

    settings = load_settings(
        vigia_api_url=api_url,
        agent_data_dir=data_dir,
        agent_log_dir=log_dir,
    )

    app = create_app(settings)
    client = TestClient(app)

    # Thread id: reutilizar del padre o generar uno nuevo
    if continue_of and continue_of in shared_thread:
        thread_id = shared_thread[continue_of]
    else:
        thread_id = os.urandom(16).hex()

    # Guardar para que casos posteriores lo reutilicen
    shared_thread[case_id] = thread_id

    # Registrar los JSONL que ya existen para solo leer los nuevos
    existing_jsonls: set[Path] = set()
    if log_dir.exists():
        for day_dir in log_dir.iterdir():
            if day_dir.is_dir():
                existing_jsonls.update(day_dir.glob("*.jsonl"))

    # Contar incidentes antes de ejecutar (para detectar si ESTE caso crea uno)
    from agent.incidents import IncidentStore as _IS
    _idb = data_dir / "incidents.db"
    incidents_before = 0
    if _idb.exists():
        _st = _IS(_idb)
        incidents_before = _st.query(period="all").get("total", 0)
        _st.close()

    result: dict[str, Any] = {
        "case_id": case_id,
        "route": None,
        "tools": [],
        "kind": None,
        "error_code": None,
        "incident_created": False,
        "incident_label": None,
        "false_alarm_count": None,
        "flagged_segments": 0,
        "message": "",
        "evidence_paths": [],
        "_data_dir": data_dir,
        "_log_dir": log_dir,
        "_own_tmp": own_tmp,
    }

    for step_i, step in enumerate(case.get("steps", [])):
        step_type = step["type"]

        if step_type == "message":
            # Preparar multipart
            files_dict: dict[str, Any] = {}
            data_dict: dict[str, str] = {
                "text": step["text"],
                "thread_id": thread_id,
            }

            video_alias = step.get("video")
            video_file = None
            if video_alias and video_alias in videos:
                video_path = REPO / videos[video_alias]["path"]
                video_file = open(video_path, "rb")
                files_dict["video"] = (
                    video_path.name,
                    video_file,
                    "application/octet-stream",
                )

            resp = client.post("/agente/mensaje", data=data_dict, files=files_dict)

            if video_file:
                video_file.close()

        elif step_type == "decision":
            body = {
                "thread_id": thread_id,
                "decision": step["decision"],
            }
            if step.get("label"):
                body["label"] = step["label"]
            if step.get("note"):
                body["note"] = step["note"]

            resp = client.post("/agente/decision", json=body)

        else:
            print(f"  [WARN] Tipo de paso desconocido: {step_type}")
            continue

        # Parsear la respuesta
        if resp.status_code == 200:
            reply = resp.json()
            result["kind"] = reply.get("kind")
            result["route"] = reply.get("route") or result["route"]
            result["error_code"] = reply.get("error_code")
            result["message"] = reply.get("message", "")

            # Contar tramos del borrador
            draft = reply.get("draft")
            if draft and draft.get("flagged_segments"):
                result["flagged_segments"] = len(draft["flagged_segments"])
        else:
            result["kind"] = "http_error"
            result["error_code"] = f"http_{resp.status_code}"
            try:
                result["message"] = resp.json().get("detail", resp.text)
            except Exception:
                result["message"] = resp.text

    # Leer solo los JSONL nuevos (creados por este caso)
    new_events: list[dict[str, Any]] = []
    if log_dir.exists():
        for day_dir in sorted(log_dir.iterdir()):
            if not day_dir.is_dir():
                continue
            for jsonl_file in sorted(day_dir.glob("*.jsonl")):
                if jsonl_file not in existing_jsonls:
                    with open(jsonl_file, encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line:
                                new_events.append(json.loads(line))

    result["tools"] = extract_tools_from_events(new_events)

    if not result["route"]:
        result["route"] = extract_route_from_events(new_events)

    # Verificar si ESTE caso creo un incidente (comparar con antes)
    if _idb.exists():
        store = _IS(_idb)
        inc_data = store.query(period="all")
        total_after = inc_data.get("total", 0)
        result["incident_created"] = total_after > incidents_before
        result["incident_label"] = (
            inc_data["latest"][0]["label"] if inc_data.get("latest") else None
        )
        result["false_alarm_count"] = inc_data.get("by_label", {}).get("false_alarm", 0)
        store.close()

    return result


# ---------------------------------------------------------------------------
# Comparacion
# ---------------------------------------------------------------------------

def compare_case(expected: dict[str, Any], observed: dict[str, Any]) -> tuple[bool, list[str]]:
    """Compara lo esperado con lo observado campo por campo.

    Returns:
        (cumple, lista_de_diferencias)
    """
    diffs: list[str] = []

    if "route" in expected:
        if observed.get("route") != expected["route"]:
            diffs.append(f"route: esperado={expected['route']}, observado={observed.get('route')}")

    if "tools" in expected:
        exp_tools = set(expected["tools"])
        obs_tools = set(observed.get("tools", []))
        if exp_tools != obs_tools:
            diffs.append(f"tools: esperado={sorted(exp_tools)}, observado={sorted(obs_tools)}")

    if "kind" in expected:
        if observed.get("kind") != expected["kind"]:
            diffs.append(f"kind: esperado={expected['kind']}, observado={observed.get('kind')}")

    if "error_code" in expected:
        if observed.get("error_code") != expected["error_code"]:
            diffs.append(f"error_code: esperado={expected['error_code']}, observado={observed.get('error_code')}")

    if "incident_created" in expected:
        if observed.get("incident_created") != expected["incident_created"]:
            diffs.append(f"incident_created: esperado={expected['incident_created']}, observado={observed.get('incident_created')}")

    if "incident_label" in expected:
        if observed.get("incident_label") != expected["incident_label"]:
            diffs.append(f"incident_label: esperado={expected['incident_label']}, observado={observed.get('incident_label')}")

    if "min_flagged_segments" in expected:
        obs_segs = observed.get("flagged_segments", 0)
        if obs_segs < expected["min_flagged_segments"]:
            diffs.append(f"flagged_segments: esperado>={expected['min_flagged_segments']}, observado={obs_segs}")

    if "false_alarm_count" in expected:
        obs_fa = observed.get("false_alarm_count", 0)
        if obs_fa != expected["false_alarm_count"]:
            diffs.append(f"false_alarm_count: esperado={expected['false_alarm_count']}, observado={obs_fa}")

    return (len(diffs) == 0, diffs)


# ---------------------------------------------------------------------------
# Generacion de la matriz
# ---------------------------------------------------------------------------

def generate_matrix(cases: list[dict[str, Any]], results: list[dict[str, Any]]) -> str:
    """Genera la tabla Markdown de la matriz de pruebas."""
    lines = [
        "# Matriz de pruebas",
        "",
        "Generada automaticamente por `scripts/run_casos.py`.",
        "",
        "| Caso | Escenario | Entrada | Esperado | Observado | Cumple | Registro |",
        "|---|---|---|---|---|---|---|",
    ]

    for case, res in zip(cases, results):
        case_id = case["id"]
        scenario = case.get("scenario", "")

        # Entrada: texto del primer paso + video si hay
        step = case["steps"][0] if case.get("steps") else {}
        entrada = step.get("text", "(decision)")[:80]
        if step.get("video"):
            entrada += f" + {step['video']}"
        if step.get("type") == "decision":
            entrada = f"decision: {step.get('decision', '')}"
            if step.get("label"):
                entrada += f", {step['label']}"

        # Esperado resumido
        exp = case.get("expected", {})
        exp_parts = []
        if exp.get("route"):
            exp_parts.append(exp["route"])
        if exp.get("kind"):
            exp_parts.append(exp["kind"])
        if exp.get("tools"):
            exp_parts.append(", ".join(exp["tools"]))
        if exp.get("incident_created"):
            label = exp.get("incident_label", "")
            exp_parts.append(f"incidente({label})")
        if exp.get("error_code"):
            exp_parts.append(exp["error_code"])
        esperado = " / ".join(exp_parts)

        # Observado resumido
        obs_parts = []
        if res.get("route"):
            obs_parts.append(res["route"])
        if res.get("kind"):
            obs_parts.append(res["kind"])
        if res.get("tools"):
            obs_parts.append(", ".join(res["tools"]))
        if res.get("incident_created"):
            label = res.get("incident_label", "")
            obs_parts.append(f"incidente({label})")
        if res.get("error_code"):
            obs_parts.append(res["error_code"])
        observado = " / ".join(obs_parts)

        # Mensaje recortado
        msg = res.get("message", "")[:160].replace("\n", " ").replace("|", "\\|")
        if msg:
            observado += f" — {msg}"
        # Recortar el observado para que la tabla no sea enorme
        if len(observado) > 200:
            observado = observado[:197] + "..."

        cumple = res.get("_cumple", False)
        marca = "SI" if cumple else "NO"

        evidence = res.get("evidence_paths", [])
        registro = ", ".join(f"`{p}`" for p in evidence) if evidence else "(sin log)"

        lines.append(
            f"| {case_id} | {scenario} | {entrada} | {esperado} | {observado} | {marca} | {registro} |"
        )

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    """Punto de entrada: corre todos los casos y genera evidencias."""
    print("=" * 60)
    print("Vigía Asistente — Corrida de casos de prueba")
    print("=" * 60)

    # Cargar casos
    if not CASOS_JSON.exists():
        print(f"ERROR: No se encontro {CASOS_JSON}")
        return 1

    with open(CASOS_JSON, encoding="utf-8") as f:
        spec = json.load(f)

    videos = spec["videos"]
    cases = spec["cases"]

    # Verificar sha256 de los videos
    print("\n--- Verificando videos ---")
    for alias, info in videos.items():
        video_path = REPO / info["path"]
        if not video_path.exists():
            print(f"ERROR: Video '{alias}' no encontrado en {info['path']}")
            return 1
        actual_sha = sha256_file(video_path)
        expected_sha = info.get("sha256", "")
        if expected_sha.startswith("<"):
            # SHA pendiente de completar: lo mostramos para que se llene
            print(f"  {alias}: SHA-256 = {actual_sha}")
            print(f"    -> Completar en casos.json")
        elif actual_sha != expected_sha:
            print(f"ERROR: SHA-256 de '{alias}' no coincide")
            print(f"  Esperado: {expected_sha}")
            print(f"  Actual:   {actual_sha}")
            return 1
        else:
            print(f"  {alias}: OK ({actual_sha[:16]}...)")

    # Verificar que la API real responda (salvo para casos con env propio)
    from dotenv import dotenv_values
    env = dotenv_values(str(REPO / ".env"))
    default_api_url = env.get("VIGIA_API_URL", "http://localhost:8000")

    print(f"\n--- Verificando API real en {default_api_url} ---")
    if not check_api_health(default_api_url):
        print("ERROR: La API real no responde o model_loaded=false")
        print("Levantala con: uvicorn api.main:app --port 8000")
        return 1
    print("  API OK, model_loaded=true")

    # Correr los casos en orden
    print(f"\n--- Corriendo {len(cases)} casos ---")
    shared_thread: dict[str, str] = {}

    # Para casos que comparten estado (P1 -> P2 -> P3)
    # P2 continua P1; P3 es independiente pero depende de que P2 haya
    # creado el incidente, asi que todos los que no tienen env propio
    # comparten un data_dir
    main_data_dir = Path(tempfile.mkdtemp(prefix="vigia_casos_data_"))
    main_log_dir = Path(tempfile.mkdtemp(prefix="vigia_casos_logs_"))

    results: list[dict[str, Any]] = []
    all_pass = True

    for case in cases:
        case_id = case["id"]
        has_own_env = bool(case.get("env"))

        if has_own_env:
            # Caso con entorno propio (P6): directorio temporal aislado
            shared_dir = None
            shared_log = None
        else:
            shared_dir = main_data_dir
            shared_log = main_log_dir

        print(f"\n  [{case_id}] {case.get('scenario', '')}")

        res = run_case(
            case=case,
            videos=videos,
            shared_thread=shared_thread,
            shared_data_dir=shared_dir,
            shared_log_dir=shared_log,
            default_api_url=default_api_url,
        )

        # Comparar
        cumple, diffs = compare_case(case.get("expected", {}), res)
        res["_cumple"] = cumple

        if cumple:
            print(f"       CUMPLE")
        else:
            print(f"       NO CUMPLE:")
            for d in diffs:
                print(f"         - {d}")
            all_pass = False

        # Resumen corto
        print(f"       route={res.get('route')} kind={res.get('kind')} "
              f"tools={res.get('tools')} incident={res.get('incident_created')}")

        results.append(res)

    # Copiar evidencias JSONL a docs/agente/evidencias/
    EVIDENCIAS_DIR.mkdir(parents=True, exist_ok=True)

    # Recoger todos los JSONL del log dir compartido (en orden cronologico)
    if main_log_dir.exists():
        shared_jsonls: list[Path] = []
        for day_dir in sorted(main_log_dir.iterdir()):
            if day_dir.is_dir():
                shared_jsonls.extend(sorted(day_dir.glob("*.jsonl")))

        # Asignar cada JSONL al caso correspondiente por orden de ejecucion
        jsonl_index = 0
        for case in cases:
            if case.get("env"):
                continue
            case_id = case["id"]
            n_runs = len(case.get("steps", []))
            case_jsonls = shared_jsonls[jsonl_index:jsonl_index + n_runs]
            jsonl_index += n_runs

            for ri, jpath in enumerate(case_jsonls):
                if n_runs == 1:
                    dest = EVIDENCIAS_DIR / f"{case_id}.jsonl"
                else:
                    dest = EVIDENCIAS_DIR / f"{case_id}-{ri + 1}.jsonl"
                shutil.copy2(jpath, dest)

                for r in results:
                    if r["case_id"] == case_id:
                        rel = str(dest.relative_to(REPO))
                        if rel not in r.get("evidence_paths", []):
                            r.setdefault("evidence_paths", []).append(rel)

    # Copiar evidencias de los casos con entorno propio (ej. P6)
    for case, res in zip(cases, results):
        if not case.get("env"):
            continue
        case_id = case["id"]
        log_dir = res.get("_log_dir")
        if not log_dir or not Path(log_dir).exists():
            continue
        own_jsonls: list[Path] = []
        for day_dir in sorted(Path(log_dir).iterdir()):
            if day_dir.is_dir():
                own_jsonls.extend(sorted(day_dir.glob("*.jsonl")))
        for ri, jpath in enumerate(own_jsonls):
            if len(own_jsonls) == 1:
                dest = EVIDENCIAS_DIR / f"{case_id}.jsonl"
            else:
                dest = EVIDENCIAS_DIR / f"{case_id}-{ri + 1}.jsonl"
            shutil.copy2(jpath, dest)
            rel = str(dest.relative_to(REPO))
            if rel not in res.get("evidence_paths", []):
                res.setdefault("evidence_paths", []).append(rel)

    # Generar la matriz
    print("\n--- Generando matriz ---")
    matrix_md = generate_matrix(cases, results)
    with open(MATRIZ_PATH, "w", encoding="utf-8") as f:
        f.write(matrix_md)
    print(f"  {MATRIZ_PATH.relative_to(REPO)}")

    # Generar resumen.json
    # Obtener versiones de prompt del LLM
    prompt_versions = {}
    try:
        from agent.config import load_settings as _ls
        from agent.llm import GeminiModel
        s = _ls()
        if s.google_api_key and s.gemini_model:
            g = GeminiModel(s)
            prompt_versions = g.prompt_versions
    except Exception:
        prompt_versions = {"router": "unknown", "composer": "unknown"}

    total_pass = sum(1 for r in results if r.get("_cumple"))
    summary = {
        "fecha": datetime.now(_BOT).isoformat(),
        "commit": git_short_sha(),
        "gemini_model": env.get("GEMINI_MODEL", "unknown"),
        "prompt_versions": prompt_versions,
        "casos_que_cumplen": total_pass,
        "total_casos": len(cases),
    }
    summary_path = EVIDENCIAS_DIR / "resumen.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"  {summary_path.relative_to(REPO)}")

    # Verificar que no haya claves en las evidencias
    print("\n--- Verificando que no haya claves en evidencias ---")
    has_keys = False
    for ef in EVIDENCIAS_DIR.glob("*.jsonl"):
        content = ef.read_text(encoding="utf-8")
        if "AIza" in content:
            print(f"  ALERTA: {ef.name} contiene una clave de Gemini")
            has_keys = True
    if not has_keys:
        print("  OK, sin claves expuestas")

    # Limpiar temporales
    for r in results:
        if r.get("_own_tmp"):
            d = r.get("_data_dir")
            l = r.get("_log_dir")
            if d and Path(d).exists():
                shutil.rmtree(d, ignore_errors=True)
            if l and Path(l).exists():
                shutil.rmtree(l, ignore_errors=True)
    if main_data_dir.exists():
        shutil.rmtree(main_data_dir, ignore_errors=True)
    if main_log_dir.exists():
        shutil.rmtree(main_log_dir, ignore_errors=True)

    # Resultado final
    print("\n" + "=" * 60)
    print(f"Resultado: {total_pass}/{len(cases)} casos cumplen")
    print("=" * 60)

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
