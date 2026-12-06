# 01 · Diseño

> Convención del repo (CLAUDE.md): identificadores en inglés; comentarios,
> docstrings y textos para el usuario en español. Por eso los nombres de código
> están en inglés (`analyze_video`) y lo que lee el operador está en español.

## 1. Vista general

Tres procesos locales y un servicio externo:

| Proceso | Puerto | Entorno | Qué hace |
|---|---|---|---|
| API de Vigía (primer parcial, **sin cambios**) | 8000 | `.venv` (torch) | Clasifica el video |
| Servicio del agente (nuevo) | 8001 | `.venv-agente` (sin torch) | LangGraph, herramientas, bitácora, log |
| Frontend Vue (existente + pestaña nueva) | 5173 | Node | Interfaz; habla con la API y con el agente |
| Gemini (Google AI Studio) | — | internet | Clasifica la intención y redacta textos. **Nunca recibe el video** |

```mermaid
flowchart LR
  U[Operador] -->|texto + video| FE[Vue · pestaña Asistente]
  FE -->|POST /agente/mensaje<br/>POST /agente/decision| AG[Servicio del agente :8001]
  AG -->|clasificar / redactar<br/>solo texto| LLM[(Gemini)]
  AG -->|POST /predict · GET /metrics · GET /modes| API[API Vigía :8000<br/>MobileNetV2 + BiLSTM]
  AG --> DB[(SQLite<br/>bitácora + pausas)]
  AG --> LOG[[logs/agente/*.jsonl]]
```

## 2. El grafo (dónde está cada patrón)

```mermaid
flowchart TD
  S([Mensaje]) --> T[start_turn<br/>limpia campos del turno]
  T --> R{router<br/>LLM · Clasificación}
  R -->|falta video o modo| ASK[ask_info<br/>pregunta]
  R -->|out_of_scope| OOS[out_of_scope<br/>se niega y explica]
  R -->|help| HLP[help]
  R -->|model_info| MI[model_info<br/>tool get_model_info]
  R -->|history| HI[history<br/>tool query_incidents]
  R -->|analyze| AN[analyze<br/>tool analyze_video → API]
  AN -->|error de la API| CMP
  AN -->|normal| CMP
  AN -->|suspicious| DR[prepare_draft<br/>borrador + resumen]
  DR --> AP[[approval<br/>⏸ interrupt]]
  AP -->|approve / correct| RG[register<br/>tool register_incident]
  AP -->|reject| CMP
  RG -->|notify = true| NT[notify<br/>tool notify_supervisor]
  RG --> CMP
  NT --> CMP
  MI --> CMP[compose<br/>respuesta final]
  HI --> CMP
  ASK --> E([Respuesta])
  OOS --> E
  HLP --> E
  CMP --> E

  classDef router fill:#e8f0ff,stroke:#3366cc
  classDef hitl fill:#fff3e0,stroke:#e67e22
  class R,ASK,OOS,HLP,MI,HI,AN router
  class DR,AP,RG,NT hitl
```

- **Patrón 1 · Router y especialistas** (azul): el nodo `router` usa el LLM para
  clasificar la intención; una función de código (`choose_route`) elige el
  especialista. Cada especialista tiene **su propia lista blanca de herramientas**.
- **Patrón 2 · Human in the loop** (naranja): `approval` pausa la ejecución con
  `interrupt()`. Nada se registra ni se notifica sin la decisión de una persona.
- **Tool use** (base, exigido por el enunciado): las herramientas tienen
  argumentos definidos y validados, y sus resultados alimentan el flujo.

## 3. Estructura de archivos nuevos

```
agent/
  __init__.py
  config.py          # Settings desde .env (URLs, clave, límites, timeouts)
  errors.py          # Códigos de error y mensajes para el usuario
  schemas.py         # Pydantic: Classification, Draft, HumanDecision, AgentReply…
  state.py           # AgentState (TypedDict), Deps y AgentContext
  vigia_client.py    # Cliente HTTP de la API original (httpx)
  uploads.py         # Guardar y validar videos subidos; upload_id
  incidents.py       # Bitácora SQLite (incidentes y notificaciones)
  tools.py           # Las 5 herramientas + ToolResult + run_tool (lista blanca y límite)
  run_log.py         # RunLog: un JSONL por ejecución
  llm.py             # Interfaz LanguageModel, GeminiModel y FakeModel (tests)
  graph.py           # Nodos, choose_route y build_graph()
  service.py         # AgentService: send_message() y decide(); guardia de pausa
  main.py            # FastAPI (puerto 8001)
  cli.py             # Conversar desde la consola
  prompts/
    router_v1.md
    composer_v1.md
  requirements.txt
.env.example
tests/agent/         # pytest sin internet (FakeModel + API falsa con httpx.MockTransport)
scripts/agent_smoke.py   # Verifica clave de Gemini, lista modelos y salud de la API
scripts/run_casos.py     # Corre los casos de 03-PRUEBAS y arma la matriz
frontend/src/tabs/AsistenteTab.vue
frontend/src/composables/useAgente.js
frontend/src/lib/agente.js (+ agente.test.js)
docs/agente/         # Este paquete + informe, casos, evidencias, matriz
```

`agent_data/` (videos subidos, `incidents.db`, `checkpoints.db`) y `logs/` van
en `.gitignore`. Las evidencias de los casos se copian a `docs/agente/evidencias/`.

## 4. Estado del grafo (`agent/state.py`)

```python
class AgentState(TypedDict, total=False):
    # Persisten entre turnos del mismo hilo (thread_id)
    messages: list[dict]        # [{"role": "user"|"agent", "text": str}], últimos 12
    pending: dict | None        # análisis a medio pedir: {"upload_id", "mode", "camera", "threshold"}
    # Se limpian en start_turn (detalle 2 del análisis)
    run_id: str
    user_text: str
    upload_id: str | None       # viene de la subida, NUNCA del LLM
    classification: dict | None
    route: str | None
    analysis: dict | None
    draft: dict | None
    decision: dict | None
    incident_id: int | None
    notified: bool
    reply: dict | None          # AgentReply en construcción
    error: dict | None
```

### 4.1 Contexto de cada ejecución (`AgentContext`)

Lo que no debe guardarse en el checkpoint (dependencias, el log abierto, los
contadores) viaja en el **contexto de ejecución** de LangGraph
(`StateGraph(AgentState, context_schema=AgentContext)` e
`invoke(..., context=AgentContext(...))`). Los nodos lo reciben como
`runtime: Runtime[AgentContext]`. Verificado con el prototipo: al reanudar una
pausa se puede pasar un contexto nuevo (otro `RunLog`, contadores en cero).

```python
@dataclass
class AgentContext:
    deps: Deps          # settings, llm, vigia, uploads, incidents
    log: RunLog         # el JSONL de ESTA ejecución
    tool_calls: int = 0 # se cuentan por ejecución (mensaje o decisión)
    llm_calls: int = 0
```

## 5. Router (`router` + `choose_route`)

### 5.1 Lo que devuelve el LLM (salida estructurada, `agent/schemas.py`)

```python
class Classification(BaseModel):
    intent: Literal["analyze", "history", "model_info", "help", "out_of_scope"]
    mode: Literal["peleas", "interior", "exterior"] | None = None
    camera: str | None = Field(None, max_length=40)     # "caja", "puerta"… si la nombra
    threshold: float | None = Field(None, ge=0, le=1)   # solo si la pide explícitamente
    period: Literal["today", "yesterday", "week", "month", "all"] | None = None
    reason: str = Field(..., max_length=200)            # por qué; va al log
```

**Entrada del LLM:** el texto del turno, los últimos 6 mensajes, un resumen de
`pending` ("hay un análisis esperando el modo") y `has_video: true/false`. El
LLM **no ve** `upload_id`, rutas de archivos ni la clave.

### 5.2 Reglas de ruta (código, no LLM)

```
out_of_scope → out_of_scope
help         → help
model_info   → model_info
history      → history (period por defecto: "week", y se dice en la respuesta)
analyze      → se mezcla con pending (lo nuevo pisa a lo viejo):
                 falta upload_id → ask_info (pide video)
                 falta mode      → ask_info (pide modo)
                 completo        → analyze
LLM falla o la salida no valida → reply kind="error", code="llm_unavailable"
                                  (si hay pending, se conserva)
```

Pregunta de modo (texto fijo): *"¿Qué quieres revisar: **peleas**, o
**riesgo de robo o asalto** en un **interior** (tienda, oficina) o en un
**exterior** (calle, estacionamiento)?"*

## 6. Especialistas

| Nodo | Herramientas permitidas | Qué produce |
|---|---|---|
| `ask_info` | ninguna | Pregunta fija según lo que falte; guarda `pending` |
| `out_of_scope` | ninguna | Negativa fija: qué no hace y qué sí puede hacer |
| `help` | ninguna | Lista fija de capacidades con un ejemplo de cada una |
| `model_info` | `get_model_info` | Métricas reales; si `n_test < 30` dice "no concluyente" y no da cifras (misma regla que `MIN_TEST_CLIPS` del frontend) |
| `history` | `query_incidents` | Conteos y últimos incidentes del período |
| `analyze` | `analyze_video` | Resultado de la API; limpia `pending` si salió bien |
| `prepare_draft` | ninguna (LLM solo para el resumen) | `Draft` con los hechos puestos por código |
| `approval` | ninguna | `interrupt({"draft": ...})`; **no hace nada antes del interrupt** |
| `register` | `register_incident` | `incident_id` |
| `notify` | `notify_supervisor` | Notificación simulada |
| `compose` | ninguna | Texto final (LLM con plantilla de respaldo) |

Decisión después de la herramienta (determinista, ver D07): `suspicious` →
borrador y aprobación; `normal` → respuesta sin incidente; error → respuesta de
error clara. El veredicto lo da el modelo del primer parcial, no el LLM.

## 7. Herramientas (`agent/tools.py`)

Todas devuelven:

```python
@dataclass
class ToolResult:
    ok: bool
    data: dict | None = None
    error: AgentError | None = None   # code, user_message, technical_detail
```

Y se llaman siempre por `run_tool(ctx, route, name, **kwargs)` (`ctx` = `AgentContext`), que:
1. rechaza la herramienta si no está en `ROUTE_TOOLS[route]` → `tool_not_allowed`;
2. rechaza si `ctx.tool_calls >= MAX_TOOL_CALLS` (4) → `tool_limit`;
3. escribe `tool_call` en el log (argumentos sin datos sensibles), ejecuta,
   escribe `tool_result` (resumen + `duration_ms`) y suma 1 al contador.

```python
ROUTE_TOOLS = {
    "analyze": {"analyze_video"},
    "model_info": {"get_model_info"},
    "history": {"query_incidents"},
    "register": {"register_incident"},
    "notify": {"notify_supervisor"},
}
```

### 7.1 `analyze_video(upload_id, mode, threshold=None)`

- Valida: `upload_id` existe en `uploads`, `mode` ∈ {peleas, interior, exterior},
  `threshold` ∈ [0, 1] o `None`.
- Llama `POST {VIGIA_API_URL}/predict` (multipart `file`, `mode`, `threshold`)
  con `httpx.Timeout(connect=3, read=180, write=60, pool=5)`.
- `data`: `verdict`, `confidence`, `mode`, `mode_label`, `model`, `reason`,
  `threshold`, `segment_seconds`, `duration_s`, `video_name`, `video_id`,
  `max_score`, `flagged_segments` (tramos consecutivos con `score ≥ threshold`,
  unidos: `[{start, end, max_score}]`) y `timeline` (`[{start, end, score}]`).
- Si sale bien, borra el video subido (privacidad, D12). Si falla la API, lo
  conserva y deja `pending` para que "intenta de nuevo" funcione.

| Lo que pasa | `code` | Mensaje para el operador |
|---|---|---|
| No conecta (API apagada) | `api_down` | "El servicio de análisis de Vigía no responde. Revisa que esté encendido y escribe «intenta de nuevo». No se registró nada." |
| Tarda más de 180 s | `api_timeout` | "El análisis tardó demasiado. Prueba con un video más corto (hasta 2 minutos)." |
| 400 / 413 de la API | `invalid_input` | "Vigía rechazó el video: {detail de la API}." |
| 503 de la API | `mode_unavailable` | "El modo {label} no está disponible ahora: {detail}. Puedes probar otro modo." |
| Otro 5xx | `api_error` | "Vigía tuvo un error interno al analizar. Intenta de nuevo en un momento." |

### 7.2 `get_model_info(mode=None)`

`GET /modes` y, para cada modo disponible, `GET /metrics?model=<modo>`.
`data` por modo: `label`, `available`, `detail`, `reason`, `n_test`,
`inconclusive` (`n_test < 30`), y solo si es concluyente: `accuracy`,
`f1_macro`, `recall_per_class`, `false_alerts`.

### 7.3 `query_incidents(period="week", camera=None)`

Consulta `incidents.db`. `data`: `period`, `from`, `to`, `total`,
`by_label` (`confirmed`, `false_alarm`, `unclear`), `by_mode`, `notified`, y
`latest` (los 5 más recientes: `id`, `created_at`, `camera`, `mode`, `label`).

### 7.4 `register_incident(draft, decision, thread_id, run_id)`

Inserta en `incidents`. Devuelve `incident_id`. Solo la llama el nodo `register`,
que solo se alcanza después de `approve` o `correct`.

### 7.5 `notify_supervisor(incident_id)`

**Simulada (D09):** inserta en `notifications` con `channel="simulado"` y el
texto que se habría enviado. Devuelve `notification_id`.

## 8. Human in the loop

### 8.1 Borrador (`Draft`)

Los hechos los pone **el código** desde el resultado de la API; el LLM solo
escribe `summary` (2–3 oraciones), con plantilla de respaldo si falla.

```python
class Draft(BaseModel):
    camera: str | None
    mode: str
    mode_label: str
    video_name: str
    duration_s: float
    verdict: Literal["suspicious"]
    confidence: float
    threshold: float
    flagged_segments: list[FlaggedSegment]   # start, end, max_score
    model_reason: str                         # "reason" de la API, tal cual
    summary: str
    created_at: str
```

### 8.2 Decisión (`HumanDecision`)

```python
class HumanDecision(BaseModel):
    decision: Literal["approve", "correct", "reject"]
    label: Literal["confirmed", "false_alarm", "unclear"] | None = None
    note: str | None = Field(None, max_length=500)
    summary: str | None = Field(None, max_length=1000)   # resumen editado
    notify: bool = False
    # Validación: "correct" exige label. "approve" usa label="confirmed".
```

| Decisión | Efecto |
|---|---|
| `approve` | Registra con `label="confirmed"`; notifica si `notify` |
| `correct` | Registra con la etiqueta, nota y resumen del operador (p. ej. `false_alarm` = falsa alarma documentada) |
| `reject` | No registra nada; el log guarda la decisión |

### 8.3 Reglas del servicio

- Mientras un hilo está pausado, `POST /agente/mensaje` responde **409** con
  "Hay un reporte esperando tu decisión…" (detalle 1 del análisis).
- `POST /agente/decision` en un hilo sin pausa → **409**.
- La pausa vive en `checkpoints.db` (`SqliteSaver`): sobrevive a reiniciar el
  servicio y a recargar la página.

## 9. Redacción (`compose`)

- LLM con `prompts/composer_v1.md`: recibe `task` (`analysis_normal`,
  `analysis_draft_summary`, `history`, `model_info`, `after_decision`, `error`)
  y `facts` (JSON). Debe escribir en español, ≤ 120 palabras, **usar solo los
  hechos**, no inventar cifras, y cerrar los análisis con "requiere revisión
  humana".
- Si el LLM falla: plantilla fija por `task` (el agente nunca se queda mudo).
  Las plantillas de análisis también cierran con "El resultado requiere revisión humana."
- El mensaje de `approval_required` no gasta otra llamada: es el `summary` del
  borrador + "¿Lo registro? Puedes aprobarlo, corregirlo o rechazarlo."
- `after_decision` y `error` usan plantilla directamente (sin LLM): ahorra cuota
  y son textos que no deben variar.
- La UI muestra los datos estructurados (tramos, cifras) aparte del texto, así
  que una mala redacción no puede cambiar los números que ve el operador.

Llamadas al LLM por ejecución: **máximo 2** (router + una redacción: `compose` o el resumen del borrador). La decisión humana no usa el LLM.

## 10. Servicio web (`agent/main.py`, puerto 8001)

| Método | Ruta | Entrada | Salida |
|---|---|---|---|
| POST | `/agente/mensaje` | multipart: `text` (1–1000), `thread_id` (opcional, 32 hex), `video` (opcional) | `AgentReply` · 400 / 413 / 409 |
| POST | `/agente/decision` | JSON: `thread_id` + `HumanDecision` | `AgentReply` · 400 / 409 |
| GET | `/agente/incidentes?period=week` | — | lista para el panel |
| GET | `/agente/pendiente?thread_id=` | — | `{paused, draft}`: recupera la tarjeta tras recargar la página (lee `get_state(...).tasks[i].interrupts`) |
| GET | `/agente/salud` | — | `{agent, llm_configured, llm_model, vigia_api: {reachable, model_loaded}}` |

```python
class AgentReply(BaseModel):
    thread_id: str
    run_id: str
    kind: Literal["answer", "question", "approval_required", "error"]
    message: str
    route: str | None = None
    analysis: dict | None = None      # resumen de analyze_video
    draft: Draft | None = None        # cuando kind = approval_required
    incident_id: int | None = None
    incidents: dict | None = None     # resultado de history
    model_info: dict | None = None
    error_code: str | None = None
```

Los errores del agente (API caída, LLM caído) vuelven con **HTTP 200 y
`kind="error"`**: la conversación sigue. Los 4xx son solo para pedidos mal
formados o conflictos. CORS: `localhost:5173` y `127.0.0.1:5173`.

## 11. Bitácora (`agent/incidents.py`, `agent_data/incidents.db`)

```sql
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,             -- ISO 8601, hora local
  thread_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  camera TEXT,
  mode TEXT NOT NULL,
  video_name TEXT NOT NULL,
  model_verdict TEXT NOT NULL,          -- lo que dijo la API
  confidence REAL NOT NULL,
  threshold REAL NOT NULL,
  flagged_segments TEXT NOT NULL,       -- JSON
  label TEXT NOT NULL CHECK (label IN ('confirmed','false_alarm','unclear')),
  decision TEXT NOT NULL CHECK (decision IN ('approve','correct')),
  summary TEXT NOT NULL,
  operator_note TEXT,
  notified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  incident_id INTEGER NOT NULL REFERENCES incidents(id),
  created_at TEXT NOT NULL,
  channel TEXT NOT NULL DEFAULT 'simulado',
  message TEXT NOT NULL
);
```

Guardar `model_verdict` y `label` juntos permite responder "¿cuántas falsas
alarmas hubo?" — es la retroalimentación que el primer parcial no tenía.

## 12. Registro de ejecución (`agent/run_log.py`)

Un archivo por ejecución: `logs/agente/AAAA-MM-DD/<run_id>.jsonl`. Una
ejecución = una llamada a `/agente/mensaje` o `/agente/decision`.

| `event` | Datos |
|---|---|
| `run_start` | `thread_id`, `kind` (message/decision), `agent_version` (git sha corto), `llm_model`, `prompt_versions`, `vigia_api_url` |
| `input` | texto (recortado a 1000), `has_video`, nombre y tamaño del video |
| `router` | `Classification` completa (incluye `reason`) y `llm_ms` |
| `route` | ruta elegida y motivo (`missing: ["mode"]`, etc.) |
| `tool_call` | `tool`, `args` (sin rutas absolutas ni bytes) |
| `tool_result` | `tool`, `ok`, resumen de `data` o `error`, `duration_ms` |
| `approval_pending` | borrador resumido |
| `human_decision` | `HumanDecision` |
| `llm_fallback` | qué llamada falló y que se usó plantilla |
| `error` | `code`, `technical_detail` |
| `reply` | `kind`, `message`, `incident_id` |
| `run_end` | `duration_ms`, `tool_calls`, `llm_calls` |

Ejemplo (recortado):

```json
{"ts":"2026-12-07T10:31:02-04:00","run_id":"r_7f3a","event":"router","data":{"intent":"analyze","mode":"interior","camera":"caja","reason":"Pide revisar un video de la caja (interior)"}}
{"ts":"2026-12-07T10:31:02-04:00","run_id":"r_7f3a","event":"route","data":{"route":"analyze"}}
{"ts":"2026-12-07T10:31:02-04:00","run_id":"r_7f3a","event":"tool_call","data":{"tool":"analyze_video","args":{"upload_id":"u_91c2","mode":"interior","threshold":null}}}
{"ts":"2026-12-07T10:31:09-04:00","run_id":"r_7f3a","event":"tool_result","data":{"tool":"analyze_video","ok":true,"verdict":"suspicious","flagged_segments":[{"start":4.0,"end":10.0,"max_score":0.81}],"duration_ms":6870}}
{"ts":"2026-12-07T10:31:10-04:00","run_id":"r_7f3a","event":"approval_pending","data":{"segments":1}}
```

Nunca se escriben: la clave de Gemini, bytes del video, frames en base64.

## 13. Límites y validaciones

| Qué | Límite | Dónde |
|---|---|---|
| Texto del operador | 1–1000 caracteres | `main.py` |
| Video | .mp4/.avi/.mov, ≤ 100 MB (se corta al pasar) | `uploads.py` (la API valida además 2 min) |
| `thread_id` | 32 caracteres hexadecimales | `main.py` |
| Modo | peleas / interior / exterior | `schemas.py` y `tools.py` |
| Umbral | [0, 1] | `schemas.py` y `tools.py` |
| Decisión humana | `HumanDecision` (correct exige label) | `schemas.py` |
| Llamadas a herramientas | ≤ 4 por turno + lista blanca por ruta | `tools.run_tool` |
| Llamadas al LLM | ≤ 2 por turno, timeout 30 s, 1 reintento | `llm.py` |
| API de Vigía | conexión 3 s, lectura 180 s | `vigia_client.py` |
| Historial en el contexto del router | últimos 6 mensajes | `graph.py` |

## 14. Configuración (`.env.example`)

```dotenv
# Servicio de predicción del primer parcial
VIGIA_API_URL=http://localhost:8000
# Google AI Studio (https://aistudio.google.com). NUNCA commitear el .env
GOOGLE_API_KEY=
# Modelo Flash disponible en tu cuenta (scripts/agent_smoke.py lista los modelos)
GEMINI_MODEL=
# Datos y registros del agente (en .gitignore)
AGENT_DATA_DIR=agent_data
AGENT_LOG_DIR=logs/agente
MAX_TOOL_CALLS=4
```

Frontend: `VITE_AGENT_URL` en `frontend/.env.local` (por defecto `http://localhost:8001`).

## 15. Privacidad y seguridad

- El video va solo a la API local; Gemini recibe texto (mensaje, conteos, tramos).
- En la capa gratuita de Gemini, Google puede usar el contenido para mejorar
  sus productos (revisar los términos vigentes en AI Studio): por eso no se le
  envían videos ni nombres de personas.
- Videos subidos: se borran después de un análisis exitoso.
- El LLM no maneja ids, rutas ni SQL: el código arma todas las consultas con
  parámetros.
- La "notificación" no sale de la máquina.
