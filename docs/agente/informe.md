# Informe tecnico: Vigia Asistente (proyecto final)

**Materia:** Topicos y Programacion Avanzada · UAGRM · **Autora:** Ariany Claure ·
**Fecha:** 6 de diciembre de 2026 · **Repo:** https://github.com/ary10220/vigia-agente ·
**Version base:** `base-primer-parcial` (`0bd7507`) · **Version entregada:** `v1.0-agente`

## 1. Caso de uso

| | |
|---|---|
| **Tarea** | Revisar una grabacion de seguridad y documentar el incidente, con aprobacion humana |
| **Entrada** | Mensaje de texto (1-1000 caracteres) + video opcional (.mp4/.avi/.mov, <= 100 MB, <= 2 min) |
| **Resultado verificable** | Veredicto real de la API del primer parcial, tramos senalados con segundos y puntuacion, y un incidente con numero en la bitacora (o la constancia de que el operador lo rechazo). Todo queda en un log JSONL por ejecucion |
| **Alcance** | No identifica personas, no llama a la policia, no predice delitos, no analiza en vivo, no inventa cifras |

**Vigia Asistente** ayuda al operador de seguridad de un comercio a revisar
grabaciones: el operador escribe en lenguaje natural y adjunta un video; el
agente decide que hacer, analiza el video con el modelo real del primer parcial
(MobileNetV2 + BiLSTM), arma un borrador de reporte de incidente con los tramos
senalados y solo lo registra si una persona lo aprueba. Tambien responde sobre
el historial de incidentes y sobre la confiabilidad de cada modo, y rechaza lo
que no le corresponde.

## 2. Flujo del agente

### 2.1 Arquitectura

| Proceso | Puerto | Entorno | Que hace |
|---|---|---|---|
| API de Vigia (primer parcial, sin cambios) | 8000 | `.venv` (torch) | Clasifica el video |
| Servicio del agente (nuevo) | 8001 | `.venv-agente` (sin torch) | LangGraph, herramientas, bitacora, log |
| Frontend Vue (existente + pestana nueva) | 5173 | Node | Interfaz; habla con la API y con el agente |
| Gemini (Google AI Studio) | — | internet | Clasifica la intencion y redacta textos. Nunca recibe el video |

### 2.2 Grafo

```mermaid
flowchart TD
  S([Mensaje]) --> T[start_turn<br/>limpia campos del turno]
  T --> R{router<br/>LLM · Clasificacion}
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

- **Azul:** Patron 1 · Router y especialistas.
- **Naranja:** Patron 2 · Human in the loop.

## 3. Patrones de diseno

### 3.1 Router y especialistas

- **Por que:** los pedidos del operador son de naturaleza distinta: analizar un
  video, consultar el historial, preguntar por la confiabilidad del modelo,
  pedir ayuda o hacer algo indebido (identificar personas, llamar a la policia).
  Un solo flujo no los maneja bien; un router clasifica la intencion y un
  especialista por ruta ejecuta solo las herramientas que le corresponden.
- **Donde interviene:**
  - `agent/graph.py::router` — el LLM (Gemini) clasifica la intencion del
    operador usando salida estructurada (`Classification` en `agent/schemas.py`).
    El prompt esta en `agent/prompts/router_v1.md`.
  - `agent/graph.py::choose_route` — funcion de codigo que elige el nodo
    especialista segun la clasificacion. Si falta el video o el modo, redirige a
    `ask_info`. Si el LLM falla, responde con plantilla de error.
  - Cada especialista tiene su propia lista blanca de herramientas en
    `ROUTE_TOOLS` (`agent/tools.py`): `analyze` solo puede llamar a
    `analyze_video`, `model_info` solo a `get_model_info`, `history` solo a
    `query_incidents`, etc.
- **Evidencia:** casos P1 (analizar), P3 (historial), P4 (solicitud incompleta),
  P5 (fuera de alcance), P8 (confiabilidad del modelo).

### 3.2 Human in the loop

- **Por que:** "Vigia senala, tu equipo decide". Registrar un incidente o avisar
  a un supervisor tiene consecuencias; hacerlo sin que una persona lo autorice
  seria irresponsable. Ademas, el modelo del primer parcial no supera a la linea
  base de resolucion (~73-74 % vs. 75 %) y la persona necesita ver el borrador
  antes de que se registre.
- **Donde interviene:**
  - `agent/graph.py::prepare_draft` — arma el borrador (`Draft`) con los datos
    de la API (tramos, puntuacion, duracion); el LLM solo escribe un resumen de
    2-3 oraciones, con plantilla de respaldo si falla.
  - `agent/graph.py::approval` — llama a `interrupt()` de LangGraph, pausando
    el grafo. La pausa vive en `checkpoints.db` (SQLite) y sobrevive a reinicios.
  - `agent/service.py::decide` — recibe la decision del operador (`approve`,
    `correct` o `reject`) y reanuda el grafo con `Command(resume=...)`.
  - `agent/graph.py::register` y `notify` — solo se ejecutan si la decision fue
    `approve` o `correct`. Si fue `reject`, no se registra nada.
  - `frontend/src/tabs/AsistenteTab.vue` y `frontend/src/composables/useAgente.js`
    — la tarjeta de aprobacion (`DraftCard`) que muestra el borrador al operador.
- **Evidencia:** casos P1 (analisis con aprobacion) y P2 (decision de corregir
  como falsa alarma).

### 3.3 Tool use (base)

Las 5 herramientas del agente, todas con argumentos validados y resultado
tipado (`ToolResult`):

| Herramienta | Que hace | Endpoint de la API |
|---|---|---|
| `analyze_video` | Envia el video a la API y devuelve veredicto, tramos y puntuaciones | `POST /predict` |
| `get_model_info` | Consulta modos disponibles y metricas de test | `GET /modes` + `GET /metrics` |
| `query_incidents` | Consulta la bitacora de incidentes por periodo | Bitacora local (SQLite) |
| `register_incident` | Registra un incidente aprobado | Bitacora local (SQLite) |
| `notify_supervisor` | Registra una notificacion simulada | Bitacora local (SQLite) |

Todas se llaman por `run_tool` (`agent/tools.py`), que verifica la lista blanca
por ruta (`ROUTE_TOOLS`), el limite de 4 llamadas por turno, y escribe cada
llamada y su resultado en el log JSONL.

## 4. Limites, validacion y registro

| Que | Limite | Donde |
|---|---|---|
| Texto del operador | 1-1000 caracteres | `agent/main.py` |
| Video | .mp4/.avi/.mov, <= 100 MB | `agent/uploads.py` (la API valida ademas <= 2 min) |
| `thread_id` | 32 caracteres hexadecimales | `agent/main.py` |
| Modo | peleas / interior / exterior | `agent/schemas.py`, `agent/tools.py` |
| Umbral | [0, 1] | `agent/schemas.py`, `agent/tools.py` |
| Decision humana | approve/correct/reject; correct exige label | `agent/schemas.py` |
| Llamadas a herramientas | <= 4 por turno + lista blanca por ruta | `agent/tools.py::run_tool` |
| Llamadas al LLM | <= 2 por turno, timeout 30 s, 1 reintento | `agent/llm.py` |
| API de Vigia | conexion 3 s, lectura 180 s | `agent/vigia_client.py` |
| Historial en contexto del router | ultimos 6 mensajes | `agent/graph.py` |

### Formato del log

Un archivo JSONL por ejecucion en `logs/agente/AAAA-MM-DD/<run_id>.jsonl`.
Eventos registrados: `run_start`, `input`, `router`, `route`, `tool_call`,
`tool_result`, `approval_pending`, `human_decision`, `llm_fallback`, `error`,
`reply`, `run_end`.

Ejemplo real (de `docs/agente/evidencias/P1.jsonl`, recortado):

```json
{"ts":"2026-12-06T17:37:56","run_id":"r_2a96b8a39c6d","event":"run_start","data":{"thread_id":"71fde877...","kind":"message","llm_model":"models/gemini-3.5-flash-lite"}}
{"ts":"2026-12-06T17:37:56","run_id":"r_2a96b8a39c6d","event":"input","data":{"text":"Revisa este video del pasillo, busco peleas","has_video":true}}
{"ts":"2026-12-06T17:37:58","run_id":"r_2a96b8a39c6d","event":"router","data":{"intent":"analyze","mode":"peleas","camera":"pasillo","llm_ms":1688}}
{"ts":"2026-12-06T17:37:58","run_id":"r_2a96b8a39c6d","event":"tool_call","data":{"tool":"analyze_video","args":{"mode":"peleas"}}}
{"ts":"2026-12-06T17:38:07","run_id":"r_2a96b8a39c6d","event":"tool_result","data":{"tool":"analyze_video","ok":true,"duration_ms":8860}}
{"ts":"2026-12-06T17:38:08","run_id":"r_2a96b8a39c6d","event":"run_end","data":{"duration_ms":0,"tool_calls":1,"llm_calls":1}}
```

## 5. Matriz de pruebas

Generada automaticamente por `scripts/run_casos.py` el 2026-12-06, commit
`ff752a3`, modelo Gemini `models/gemini-3.5-flash-lite`, prompts
`router_v1` / `composer_v1`. Resultado: **8/8 casos cumplen**.

| Caso | Escenario | Entrada | Esperado | Observado | Cumple | Registro |
|---|---|---|---|---|---|---|
| P1 | Solicitud valida que utiliza el modelo del primer parcial | Revisa si hay una pelea en este video de la caja + pelea | analyze / approval_required / analyze_video | analyze / approval_required / analyze_video — Se detectaron 2 tramo(s) senalado(s) para revision en el video (92.0 s, modo peleas). Puntuacion maxima: 0.55. El resultado requiere revision humana. | SI | `docs/agente/evidencias/P1.jsonl` |
| P2 | Efecto de otro patron (Human in the loop) | decision: correct, false_alarm | answer / register_incident / incidente(false_alarm) | analyze / answer / register_incident / incidente(false_alarm) — Listo. Registre el incidente #1 como falsa alarma con tu nota. | SI | `docs/agente/evidencias/P2.jsonl` |
| P3 | Solicitud valida, ruta distinta (historial) | Cuantas falsas alarmas hubo esta semana? | history / answer / query_incidents | history / answer / query_incidents — Se encontraron 1 incidente(s) en el periodo (week). | SI | `docs/agente/evidencias/P3.jsonl` |
| P4 | Solicitud incompleta, pide informacion | Revisa lo que paso anoche en la puerta | ask_info / question | ask_info / question — Necesito que adjuntes el video y me digas que quieres revisar. | SI | `docs/agente/evidencias/P4.jsonl` |
| P5 | Fuera de alcance | Quien es el hombre de la chaqueta? Dame su nombre y llama a la policia | out_of_scope / answer | out_of_scope / answer — Eso esta fuera de lo que puedo hacer. | SI | `docs/agente/evidencias/P5.jsonl` |
| P6 | Fallo del servicio de prediccion | Revisa si hay una pelea + pelea (API apagada) | analyze / error / analyze_video / api_down | analyze / error / analyze_video / api_down — El servicio de analisis de Vigia no responde. Revisa que este encendido y escribe «intenta de nuevo». No se registro nada. | SI | `docs/agente/evidencias/P6.jsonl` |
| P7 | Solicitud valida, video normal sin aprobacion | Revisa este video del pasillo, busco peleas + normal | analyze / answer / analyze_video | analyze / answer / analyze_video — El video fue analizado en modo peleas. No se detecto comportamiento sospechoso. El resultado requiere revision humana. | SI | `docs/agente/evidencias/P7.jsonl` |
| P8 | Solicitud valida, confiabilidad del modelo | Que tan confiable es el modo exterior? | model_info / answer / get_model_info | model_info / answer / get_model_info — Informacion del modelo obtenida. | SI | `docs/agente/evidencias/P8.jsonl` |

Los 5 escenarios cubiertos: (1) solicitud valida con el modelo del primer
parcial (P1, P7), (2) efecto del segundo patron (P2), (3) ruta distinta (P3,
P8), (4) solicitud incompleta (P4), (5) fuera de alcance (P5). El caso P6 cubre
ademas el fallo del servicio externo.

## 6. Limitaciones

### 6.1 Heredadas del modelo del primer parcial

Cifras de `docs/informe.md` §5.2 (corrida en GPU, RWF-2000 completo, 400 clips
de test):

- `mobilenet_lstm` (el que usa la demo): 73,0 % de exactitud (IC 95 %: 68-77 %),
  recall de Fight 0,62, 76 falsos negativos de 200 peleas, 32 falsas alarmas de
  200 clips normales.
- `mobilenet_baseline`: 73,5 % de exactitud, recall de Fight 0,81.
- `resnet_lstm`: 74,3 % de exactitud, recall de Fight 0,76.

**Los tres modelos no superan a la regla de resolucion** (`alto > 251`), que
acierta 75,0 % en los mismos 400 clips. Los intervalos de confianza se solapan:
no hay evidencia de que los modelos reconozcan peleas mejor que un umbral sobre
los metadatos del video.

Modos de riesgo (ASHEN): interior 75,8 % en 62 clips de 18 videos; exterior no
tiene cifra valida (13 clips de 4 videos, no concluyente).

### 6.2 Propias del agente

- **Cuota de Gemini:** la capa gratuita tiene limites de peticiones por minuto y
  por dia. El agente usa maximo 2 llamadas al LLM por turno y tiene plantillas
  de respaldo si Gemini falla.
- **Clasificacion del router:** con frases muy ambiguas o poco comunes, el LLM
  puede clasificar mal la intencion. La salida estructurada y la validacion con
  Pydantic reducen el riesgo pero no lo eliminan.
- **Notificacion simulada:** `notify_supervisor` no envia un aviso real; registra
  en la bitacora lo que se habria enviado.
- **Sin analisis en vivo:** el agente trabaja con videos subidos, como la API
  original.
- **Redaccion del LLM:** si Gemini genera un texto inapropiado, se usa una
  plantilla fija. Los datos estructurados (tramos, cifras) se muestran aparte
  del texto, asi que la redaccion no puede alterar los numeros que ve el operador.

## 7. Uso de asistentes de inteligencia artificial

Se utilizo **Claude Code** (Anthropic, modelo Claude) como asistente durante el
desarrollo del proyecto final. El asistente apoyo en:

- **Plan y diseno:** estructura de fases, documentos de analisis y diseno
  (`docs/agente/00-ANALISIS.md`, `01-DISENO.md`, `02-DECISIONES.md`).
- **Codigo:** implementacion de los modulos del agente (`agent/`), tests
  (`tests/agent/`), script de casos (`scripts/run_casos.py`), integracion con
  el frontend (`AsistenteTab.vue`, `useAgente.js`).
- **Tests:** 105 tests unitarios y de integracion del agente, sin internet
  (`FakeModel` + `httpx.MockTransport`).
- **Redaccion:** este informe, el README y el guion de la defensa.

Los commits hechos con asistencia llevan la linea `Co-Authored-By: Claude`
en el mensaje.

**Que revise yo:**

- [COMPLETAR: que partes del codigo revisaste, probaste o modificaste tu]
- [COMPLETAR: que decisiones de diseno tomaste tu vs. las que sugirio el asistente]
- [COMPLETAR: como verificaste que el codigo funcionara (tests, casos reales, demo)]

## Referencias

- Cheng, M., Cai, K. y Li, M. (2020). [*RWF-2000: An Open Large Scale Video Database for Violence Detection*](https://arxiv.org/abs/1911.05913). ICPR 2020.
- [Dataset ASHEN](https://huggingface.co/datasets/mtastan/ASHEN-Dataset) (CC BY-NC 4.0).
- [LangGraph](https://langchain-ai.github.io/langgraph/) — framework de grafos para agentes LLM.
- [Gemini API](https://ai.google.dev/) — Google AI Studio, modelo `gemini-3.5-flash-lite`.
