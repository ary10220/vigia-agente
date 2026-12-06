# Fase 3 · Human in the loop (patrón 2)

**Objetivo:** cuando la API devuelve `suspicious`, el agente arma un borrador
de reporte y **se pausa**. El operador lo aprueba, lo corrige o lo rechaza, y
recién entonces se registra el incidente (y se notifica si lo pidió). La pausa
sobrevive a reiniciar el servicio.

**Tiempo:** 2 h · **Requisitos:** R6 (resultado real en el flujo), R10, R11
(patrón Human in the loop)

**Referencias:** `01-DISENO.md` §2, §4.1, §8 (borrador, decisión, reglas),
§11 (bitácora). `00-ANALISIS.md` §5 (los tres detalles de LangGraph).

## Tareas

1. **Checkpointer persistente:** `SqliteSaver(sqlite3.connect(<AGENT_DATA_DIR>/checkpoints.db,
   check_same_thread=False))` (paquete `langgraph-checkpoint-sqlite`). FastAPI
   atiende en varios hilos, por eso `check_same_thread=False`.
2. **Nodos nuevos en `agent/graph.py`:**
   - `prepare_draft`: arma `Draft` con los hechos del resultado de la API (código)
     y pide al LLM solo `summary` (`task="analysis_draft_summary"`), con
     plantilla de respaldo.
   - `approval`: **nada antes de `interrupt()`** (al reanudar, LangGraph vuelve
     a ejecutar el nodo desde el principio):
     ```python
     def approval(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
         """Pausa hasta que una persona decida. No tiene efectos antes del interrupt."""
         raw = interrupt({"draft": state["draft"]})
         decision = HumanDecision.model_validate(raw)
         runtime.context.log.event("human_decision", **decision.model_dump())
         return {"decision": decision.model_dump()}
     ```
   - `after_approval(state) -> str`: `approve`/`correct` → `register`; `reject` → `compose`.
   - `register`: `run_tool(..., "register_incident", ...)`; `approve` guarda
     `label="confirmed"`; `correct` guarda la etiqueta, la nota y el resumen
     del operador.
   - `after_register(state) -> str`: `notify` si `decision.notify`, si no `compose`.
   - `notify`: `run_tool(..., "notify_supervisor", incident_id=...)`.
   - `compose` con `task="after_decision"` usa **plantilla** (sin LLM):
     - aprobado: "Listo. Registré el incidente #{id} como confirmado{ y avisé al encargado}."
     - corregido: "Listo. Registré el incidente #{id} como {etiqueta en español}{ con tu nota}."
     - rechazado: "Entendido, descarté el reporte. No se registró nada."
   - Cambiar la arista: `analyze` → `suspicious` → `prepare_draft` → `approval`.
3. **`agent/service.py`:**
   ```python
   def is_paused(self, thread_id: str) -> bool:
       return bool(self.graph.get_state(self._config(thread_id)).next)

   def send_message(...):
       if self.is_paused(thread_id):
           raise PendingApproval()          # main.py → 409
       ...
       # si el resultado trae "__interrupt__": kind="approval_required", draft y
       # message = draft.summary + "¿Lo registro? Puedes aprobarlo, corregirlo o rechazarlo."

   def decide(self, thread_id: str, decision: HumanDecision) -> AgentReply:
       if not self.is_paused(thread_id):
           raise NoPendingApproval()        # main.py → 409
       log = RunLog(..., kind="decision")
       result = self.graph.invoke(Command(resume=decision.model_dump()),
                                  self._config(thread_id),
                                  context=AgentContext(self.deps, log))
       ...
   ```
   La decisión es **otra ejecución** con su propio `run_id` y su propio JSONL
   (gracias a `AgentContext`).
4. **`agent/cli.py`:** comandos `/aprobar [--avisar]`, `/corregir <confirmed|false_alarm|unclear> "nota"`,
   `/rechazar`. Si hay una pausa y se escribe otra cosa, muestra el aviso del 409.
   Al arrancar muestra el `thread_id`, y `python -m agent.cli --hilo <id>` retoma
   un hilo existente. La decisión se valida con `HumanDecision` **antes** de
   reanudar, para no reanudar con datos inválidos.
5. **Tests `tests/agent/test_approval.py`** (abajo).

## Tests de esta fase

| Test | Qué comprueba |
|---|---|
| Pausa | Video sospechoso → `kind="approval_required"`, `draft` con tramos, **0 incidentes** en la bitácora |
| Aprobar | `approve` → 1 incidente `confirmed`; sin notificación |
| Aprobar y avisar | `approve` + `notify=true` → incidente con `notified=1` y 1 fila en `notifications` |
| Corregir | `correct` + `false_alarm` + nota → incidente con esa etiqueta y nota |
| Corregir sin etiqueta | `HumanDecision(decision="correct")` → error de validación (400 en la API) |
| Rechazar | `reject` → 0 incidentes; el log tiene `human_decision` |
| Persistencia | Pausa con un `AgentService`; se crea **otro** `AgentService` con la misma carpeta de datos; `decide()` funciona |
| 409 al escribir en pausa | `send_message` con pausa pendiente → `PendingApproval`; la pausa sigue ahí |
| 409 al decidir sin pausa | `decide` en un hilo sin pausa → `NoPendingApproval` |
| Normal no pausa | Video `normal` → `kind="answer"`, sin `draft` |
| Logs separados | Mensaje y decisión dejan **dos** JSONL con distinto `run_id` y el mismo `thread_id` |

## Criterios de terminado

- [ ] `pytest tests/agent -q` en verde
- [ ] En la consola, con Gemini y la API reales:
      `/video data/casos/RTHTRS_718.avi revisa si hay una pelea en la caja` →
      borrador con tramos → `/corregir false_alarm "eran amigos jugando"` →
      "Registré el incidente #1 como falsa alarma…" → "¿cuántas falsas alarmas
      hubo esta semana?" → 1
- [ ] Cortar la consola en plena pausa, volver a abrirla con el mismo hilo y
      decidir: funciona

## Commits sugeridos (rama `feat/agente-aprobacion`)

```
feat(agente): checkpointer sqlite para pausas persistentes
feat(agente): borrador de incidente y pausa de aprobacion
feat(agente): registrar y notificar tras la decision humana
feat(agente): consola con aprobar, corregir y rechazar
test(agente): aprobacion humana y persistencia de la pausa
```

## Prompt para Claude Code

```
Ejecuta la Fase 3 de docs/agente/fases/FASE-3-human-in-the-loop.md.
Contratos en docs/agente/01-DISENO.md §4.1 y §8. Ten en cuenta los tres
detalles de LangGraph de docs/agente/00-ANALISIS.md §5: el nodo approval no
puede tener efectos antes de interrupt(), un mensaje nuevo con una pausa
pendiente debe rechazarse (no descartar la pausa) y los campos del turno se
limpian en start_turn.
La decisión humana es otra ejecución con su propio RunLog vía AgentContext.
Rama feat/agente-aprobacion. Corre pytest tests/agent -q y muéstrame una sesión
de consola completa (pausa → corregir → historial). Propón commits y ESPERA mi OK.
```
