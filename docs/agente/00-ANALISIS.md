# 00 · Análisis

## 1. El caso de uso en una frase

**Vigía Asistente** ayuda al operador de seguridad de un comercio a revisar
grabaciones: el operador escribe en lenguaje natural y adjunta un video; el
agente decide qué hacer, analiza el video con **el modelo real del primer
parcial**, arma un borrador de reporte de incidente con los tramos señalados y
**solo lo registra si una persona lo aprueba**. También responde sobre el
historial de incidentes y sobre la confiabilidad de cada modo, y rechaza lo que
no le corresponde.

| | |
|---|---|
| **Tarea** | Revisar una grabación y documentar el incidente, con aprobación humana |
| **Entrada** | Mensaje de texto (≤ 1000 caracteres) + video opcional (.mp4/.avi/.mov, ≤ 100 MB, ≤ 2 min) |
| **Resultado verificable** | Veredicto real de la API, tramos señalados con segundos y puntuación, y un incidente con número en la bitácora (o la constancia de que el operador lo rechazó). Todo queda en un log JSONL por ejecución |
| **Usuario** | Operador o encargado de seguridad del comercio |

### Qué NO hace (alcance)

- No identifica personas ni describe rasgos de nadie.
- No llama a la policía ni toma acciones fuera de Vigía (la "notificación al
  encargado" es simulada y queda registrada).
- No predice delitos futuros ni afirma que hubo un delito: dice "tramo
  señalado para revisión", igual que la app original.
- No analiza en vivo: trabaja con videos subidos (como la API original).
- No inventa cifras: los números salen de la API o de la bitácora.

## 2. Requisitos del enunciado, uno por uno

| Id | Requisito (enunciado) | Cómo se cumple | Verificable con |
|---|---|---|---|
| R1 | Tarea concreta del mismo dominio | Revisión de grabaciones de seguridad y registro de incidentes | §1 de este archivo e informe |
| R2 | Aprovechar el servicio de predicción existente | La herramienta `analyze_video` llama a `POST /predict` de la API original por HTTP | Test de integración + log con `herramienta_llamada` |
| R3 | Definir tarea, entrada y resultado verificable | Tabla de §1; contratos en `01-DISENO.md` | Informe |
| R4 | Acceso al agente desde la aplicación web | Pestaña "Asistente" en el Vue existente | Demo |
| R5 | Exponer el servicio original como herramienta | `agent/tools.py::analyze_video` (y `get_model_info` sobre `/metrics` y `/modes`) | Código + tests |
| R6 | Usar su resultado real en el flujo principal | El veredicto y los tramos de la API deciden si hay borrador y aprobación | Caso P1 |
| R7 | Un LLM decide: pedir información, ejecutar operación o responder | Router con Gemini y salida estructurada | Casos P1–P4 + log `router` |
| R8 | Validar entradas | Texto, video, modo, umbral, decisión humana, `thread_id` | Tests de validación |
| R9 | Acotar llamadas a herramientas | Lista blanca por ruta + máximo 4 por turno | Test de límite |
| R10 | Registrar ruta, herramientas, resultados y errores | Log JSONL por ejecución en `logs/agente/` | Evidencias en `docs/agente/evidencias/` |
| R11 | Al menos 2 patrones en el mismo caso | **Router y especialistas** + **Human in the loop** (Tool use como base) | Informe + defensa |
| R12 | ≥ 5 casos reproducibles con entrada, esperado, observado y log | 7 casos en `03-PRUEBAS.md`; `scripts/run_casos.py` genera la matriz | `docs/agente/matriz.md` |
| R13 | Repo individual, versión base, código, autoría, instrucciones | Repo `vigia-agente` con historial completo y etiqueta `base-primer-parcial` | GitHub |
| R14 | Informe breve: diagrama, justificación, matriz, declaración de IA | `docs/agente/informe.md` | Archivo |
| R15 | Defensa de 2 minutos | Guion en `plantillas/DEFENSA.md` + video de respaldo | Ensayo cronometrado |

## 3. Lo que hay en el repo base (verificado en el código)

### API (`api/main.py`, `api/modes.py`, `api/schemas.py`)

| Endpoint | Uso en el agente |
|---|---|
| `GET /health` | Salud: `model_loaded`, `device`, `model` |
| `GET /modes` | Modos `peleas`, `interior`, `exterior` con `available`, `detail` y `reason` |
| `GET /metrics?model=<modo o modelo>` | Métricas de test (`final.accuracy`, `f1_per_class`, `recall_per_class`, `confusion_matrix`, `n_test`, `false_alerts`…) |
| `POST /predict` (multipart: `file`, `threshold`, `mode`) | Veredicto `suspicious`/`normal`, `confidence`, `segments` de 2 s con `score`, `video_id`, `reason`, `video.duration_s` |
| `POST /predict/clip` | Igual, entre `start_sec` y `end_sec` (solo para la fase opcional) |
| `GET /preprocessing_demo?video_id=` | Los 16 frames (no se usa en el agente; pesan mucho en base64) |

- **Errores que ya devuelve:** 400 (sin video, vacío, formato, umbral fuera de
  [0,1], rango inválido), 413 (> 100 MB o > 2 min), 415 (no multipart), 503
  (modo sin pesos o sin métricas). El agente los traduce a mensajes claros.
- **Regla del veredicto:** tramos de 2 s; hay alerta si la puntuación supera el
  umbral durante **más de 3 s seguidos** (o cubre todo lo analizado). El agente
  **no recalcula el veredicto**: usa el que da la API.
- **Modos:** `exterior` es **no concluyente** (13 clips de 4 videos) y la API lo
  dice en `reason`. `interior` tiene 75,8 % en 62 clips de 18 videos. El agente
  debe transmitirlo, no esconderlo.
- **Los pesos (`artifacts/*.pt`) no están en git** (`.gitignore`). En la máquina
  de la demo hay que copiarlos a `artifacts/` o la API responde 503.
- **CORS** de la API solo permite `localhost:5173`. No afecta al agente (llama
  de servidor a servidor), pero el servicio del agente necesita su propio CORS.

### Frontend (`frontend/`)

- Vue 3 + Vite. Las pestañas se declaran en el arreglo `tabs` de `App.vue`
  (Analizar, Lote, Métricas, Datos, Historial) y se navega por `#hash`.
- Cliente de la API en `composables/useApi.js`; URL en `config.js`
  (`VITE_API_URL`). El agente sigue el mismo patrón con `VITE_AGENT_URL`.
- **El historial vive solo en el navegador** (`useHistorial.js`, `localStorage`,
  20 entradas). Por eso el agente tiene su propia bitácora en SQLite: es una
  capacidad nueva, no una copia.
- Estilos en `vigia.css` (clases `card`, `badge`, `tab-content`, `section-heading`…):
  la pestaña nueva los reutiliza para no desentonar.

### Entorno y reglas

- `requirements.txt` fija `torch==2.3.1` → **Python 3.10 a 3.12**.
- `langchain-google-genai 4.5.4` exige **Python ≥ 3.11** (verificado en sus
  metadatos). Conclusión: usar **Python 3.11 o 3.12** en la máquina de la demo.
- El agente va en **otro entorno virtual** (`.venv-agente`) porque no necesita
  torch y así no hay choques de versiones con numpy 1.26 / fastapi 0.111.
- `CLAUDE.md` del repo exige: comentarios y docstrings en español (Google
  style), type hints, Conventional Commits cortos, ramas `feat/*`/`fix/*`, PR,
  nunca push a `main`. **El agente sigue las mismas reglas.**
- Tests con pytest (`tests/`), con fixtures de video sintético
  (`tests/fixtures/sample_video.mp4`, 3 s). El frontend tiene vitest.
- Historial de autoría: 142 commits de 4 integrantes; etiqueta existente
  `modelos-2026-11-02`. El último commit del primer parcial es `0bd7507`.

## 4. Antes y ahora

| | Vigía (primer parcial) | Vigía Asistente (proyecto final) |
|---|---|---|
| Cómo se usa | Botones: subir, analizar, mover umbral | Conversación en lenguaje natural, con video adjunto |
| Quién decide qué hacer | La persona, paso a paso | El agente (LLM) decide la ruta; el código valida |
| Datos que faltan | La persona se da cuenta sola | El agente los pide ("¿interior o exterior?") |
| Después del veredicto | Nada: la persona mira y recuerda | Borrador de reporte con tramos → aprobación → incidente registrado |
| Historial | 20 entradas en el navegador | Bitácora SQLite consultable ("¿cuántas falsas alarmas esta semana?") |
| Confiabilidad | Pestaña Métricas | El agente la explica en contexto y avisa si el modo es no concluyente |
| Pedidos indebidos | No aplica | Se niega con explicación (identificar personas, llamar a la policía) |
| Trazabilidad | Logs de uvicorn | Log JSONL por ejecución: ruta, herramientas, resultados, errores |

## 5. Verificación técnica previa (prototipo)

Se armó un grafo mínimo con LangGraph 1.2.25 + `langgraph-checkpoint-sqlite`
3.1.3, un router falso y la API simulada con `httpx.MockTransport`. Resultados:

| Qué se probó | Resultado |
|---|---|
| Rutas condicionales (pedir datos / fuera de alcance / analizar) | ✅ |
| `interrupt()` pausa y devuelve el borrador en `__interrupt__` | ✅ |
| La pausa **sobrevive** a crear otro grafo con la misma base SQLite (simula reiniciar el servidor) | ✅ |
| Reanudar con `Command(resume={...})` | ✅ |
| `ChatGoogleGenerativeAI(...).with_structured_output(Modelo)` existe (método `json_schema` por defecto) | ✅ |

**Tres detalles encontrados (ya resueltos en el diseño):**

1. Si llega un mensaje nuevo a un hilo que está pausado esperando aprobación,
   LangGraph **descarta la pausa en silencio**. → El servicio responde
   `409 Conflict` ("hay una aprobación pendiente") hasta que el operador decida.
2. Las claves del estado **persisten entre turnos** del mismo hilo (la decisión
   del turno anterior seguía ahí). → El primer nodo de cada turno limpia los
   campos del turno (`start_turn`).
3. Detalle de LangGraph: al reanudar, el nodo que llamó a `interrupt()` **se
   vuelve a ejecutar desde el principio**. → El nodo `approval` no hace nada
   antes de `interrupt()`; registrar y notificar van en nodos aparte.

## 6. Riesgos y mitigación

| Riesgo | Mitigación |
|---|---|
| Cuota gratuita de Gemini agotada en la demo | Temperatura 0, máximo 2 llamadas al LLM por turno, respuesta de respaldo con plantilla si el LLM falla, y video grabado de la demo |
| La API tarda (video de 2 min en CPU) | Para la demo, clips de 5–10 s; timeout de lectura de 180 s; conexión de 3 s para fallar rápido si está apagada |
| Pesos `.pt` ausentes en la máquina de la demo | Lista de control en Fase 0 y `GET /agente/salud` muestra el estado de la API antes de empezar |
| El LLM clasifica mal una intención | Salida estructurada validada con Pydantic, ejemplos en el prompt, y tests con frases variadas |
| El LLM "inventa" cifras al redactar | Las cifras se muestran desde datos estructurados en la UI; el texto del LLM es complementario y el prompt prohíbe inventar |
| Python 3.10 en la máquina | Instalar 3.11 o 3.12 (Fase 0) |
| Falta de tiempo | **Orden de recorte:** (1) Fase 7 opcional, (2) panel de incidentes en la UI, (3) ruta `model_info` (y su caso P8), (4) notificación simulada. **Nunca se recortan:** router, aprobación humana, log, los 5 casos obligatorios |

## 7. Trazabilidad: requisito → fase → evidencia

| Requisito | Fase | Evidencia |
|---|---|---|
| R13 repo y versión base | 0 | Etiqueta `base-primer-parcial`, historial en GitHub |
| R2, R5 servicio como herramienta | 1 | `agent/tools.py`, `tests/agent/test_tools.py` |
| R8 validación | 1, 2, 4 | `tests/agent/test_validation.py` |
| R7, R11 (router) | 2 | `agent/graph.py`, `agent/prompts/router_v1.md`, `tests/agent/test_router.py` |
| R9 límites | 2 | `tests/agent/test_limits.py` |
| R10 registro | 1, 2, 3 | `logs/agente/…jsonl`, `tests/agent/test_run_log.py` |
| R6, R11 (human in the loop) | 3 | `agent/graph.py` (nodo `approval`), `tests/agent/test_approval.py` |
| R4 acceso web | 4 | `frontend/src/tabs/AsistenteTab.vue` |
| R12 casos | 5 | `docs/agente/casos.json`, `docs/agente/evidencias/`, `docs/agente/matriz.md` |
| R14 informe | 6 | `docs/agente/informe.md` |
| R15 defensa | 6 | `docs/agente/DEFENSA.md` + video de respaldo |
