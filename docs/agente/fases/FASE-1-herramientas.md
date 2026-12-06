# Fase 1 · Herramientas, bitácora y registro

**Objetivo:** todas las piezas que el grafo va a usar, probadas por separado:
configuración, errores, cliente de la API, subidas, bitácora SQLite, las 5
herramientas con su lista blanca y su contador, y el log JSONL. Todavía sin LLM
ni grafo.

**Tiempo:** 2–3 h · **Requisitos:** R2, R5 (servicio como herramienta), R8
(validación), R9 (acotar llamadas), R10 (registro)

**Referencias:** `01-DISENO.md` §7 (herramientas), §11 (bitácora), §12 (log),
§13 (límites), §14 (configuración).

## Tareas

1. **`agent/config.py`**: `Settings` (dataclass congelada) leída de `.env` con
   `python-dotenv`: `vigia_api_url`, `google_api_key`, `gemini_model`,
   `agent_data_dir`, `agent_log_dir`, `max_tool_calls` (4), `api_connect_timeout` (3),
   `api_read_timeout` (180), `llm_timeout` (30). Función `load_settings(**overrides)`
   para que tests y `run_casos.py` cambien valores (D13).
2. **`agent/errors.py`**: `AgentError` (dataclass: `code`, `user_message`,
   `technical_detail`) y una función por código de la tabla §7.1 más
   `tool_not_allowed`, `tool_limit`, `llm_unavailable`, `upload_not_found`.
   Los mensajes para el usuario se escriben **una sola vez aquí**.
3. **`agent/vigia_client.py`**: `VigiaClient(settings, transport=None)` sobre
   `httpx.Client` (el `transport` permite `MockTransport` en tests). Métodos
   `health()`, `modes()`, `metrics(model)`, `predict(path, filename, mode, threshold)`.
   Convierte `ConnectError`, `TimeoutException` y códigos HTTP en `AgentError`
   (nunca deja escapar una excepción de httpx).
4. **`agent/uploads.py`**: `UploadStore(dir)` con `save(filename, stream) -> Upload`
   (`upload_id = "u_" + 12 hex`, valida extensión .mp4/.avi/.mov, corta al pasar
   100 MB, calcula sha256), `get(upload_id)`, `delete(upload_id)`. El nombre en
   disco es `<upload_id><ext>`: nunca se usa el nombre que mandó el usuario
   como ruta.
5. **`agent/incidents.py`**: `IncidentStore(db_path)` con el esquema de §11,
   `add_incident(...) -> int`, `add_notification(...) -> int`,
   `query(period, camera=None) -> dict` (rangos: today, yesterday, week = últimos
   7 días, month = últimos 30, all). SQL siempre con parámetros `?`.
6. **`agent/run_log.py`**: `RunLog(log_dir, thread_id, kind)` crea
   `logs/agente/AAAA-MM-DD/<run_id>.jsonl`; `event(name, **data)` agrega una
   línea con `ts` (ISO con zona) y `run_id`; `sanitize()` quita claves como
   `api_key`, valores `bytes`, cadenas que empiecen con `data:image` y rutas
   absolutas. `run_id = "r_" + 12 hex`.
7. **`agent/tools.py`**:
   - `ToolResult` (ok, data, error).
   - Las 5 funciones de §7.1–7.5, cada una con validación de argumentos y
     docstring en español.
   - `flagged_segments(timeline, threshold)`: une tramos consecutivos con
     `score >= threshold` → `[{start, end, max_score}]`.
   - `ROUTE_TOOLS` y `run_tool(ctx, route, name, **kwargs)`, donde `ctx` es el
     `AgentContext` de `01-DISENO.md` §4.1 (dependencias, `RunLog` y contador
     `tool_calls`). En esta fase se define un `AgentContext` mínimo en
     `agent/state.py`; la Fase 2 lo completa. Lista blanca → contador →
     log `tool_call` → ejecutar → log `tool_result` con `duration_ms`.
   - `get_model_info` marca `inconclusive = n_test < 30` (misma regla que
     `MIN_TEST_CLIPS` en `frontend/src/lib/metrics.js`) y en ese caso no
     devuelve exactitud.
8. **Tests** (ver tabla de `03-PRUEBAS.md` §6): `test_vigia_client.py`,
   `test_tools.py`, `test_incidents.py`, `test_run_log.py` y la parte de
   subidas de `test_validation.py`. `tests/agent/conftest.py` con:
   - `fake_api`: `httpx.MockTransport` que responde como la API real (copiar la
     forma de `PredictResponse` de `api/schemas.py`) y permite forzar 400, 413,
     503, conexión rechazada y timeout;
   - `tmp_settings`: `load_settings` apuntando a carpetas temporales.

## Detalles importantes

- `analyze_video` **borra el video solo si el análisis salió bien** (D12). Si la
  API falló, el video queda para reintentar.
- **Dos entornos, dos juegos de tests.** `.venv` (torch) no tiene LangGraph y
  `.venv-agente` no tiene torch. Por eso:
  - `tests/agent/conftest.py` empieza con `pytest.importorskip("langgraph")`;
  - los tests del primer parcial se corren con `.venv`: `pytest tests --ignore=tests/agent`;
  - los del agente con `.venv-agente`: `pytest tests/agent`.
  Esto va también en el README (Fase 6).

## Criterios de terminado

- [ ] `pytest tests/agent -q` en verde con `.venv-agente`, sin internet
- [ ] `pytest tests --ignore=tests/agent -q` (los del primer parcial) sigue en verde con `.venv`
- [ ] Con la API real encendida, desde una consola de Python:
      `analyze_video(...)` con `data/casos/RTHTRS_718.avi` devuelve
      `verdict="suspicious"` y `flagged_segments` no vacío
- [ ] Con la API apagada, la misma llamada devuelve `ToolResult(ok=False)` con
      `code="api_down"` y el mensaje de la tabla
- [ ] Ningún archivo de log contiene la clave ni bytes de video

## Commits sugeridos (rama `feat/agente-herramientas`)

```
feat(agente): configuracion y errores con mensajes claros
feat(agente): cliente http de la api de vigia
feat(agente): guardar y validar videos subidos
feat(agente): bitacora sqlite de incidentes
feat(agente): registro jsonl por ejecucion
feat(agente): herramientas con lista blanca y limite
test(agente): herramientas, cliente y bitacora
```

## Prompt para Claude Code

```
Ejecuta la Fase 1 de docs/agente/fases/FASE-1-herramientas.md.
Respeta exactamente los nombres, contratos y mensajes de docs/agente/01-DISENO.md
(§7, §11, §12, §13, §14) y las reglas de CLAUDE.md (comentarios y docstrings en
español, type hints, nombres en inglés).
No toques api/ ni frontend/.
Trabaja en la rama feat/agente-herramientas. Ve tarea por tarea; al terminar
cada una corre sus tests. Al final corre `pytest tests/agent -q` y muéstrame:
la lista de archivos, el resultado de los tests y el diff resumido.
Propón los commits (uno por cambio lógico, Conventional Commits cortos) y
ESPERA mi OK antes de commitear.
```
