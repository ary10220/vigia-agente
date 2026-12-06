# Fase 4 · Servicio web y pestaña "Asistente"

**Objetivo:** el agente se usa desde la aplicación web de Vigía: un servicio
FastAPI en el puerto 8001 y una pestaña nueva en el Vue existente, con chat,
video adjunto y la tarjeta de aprobación.

**Tiempo:** 3 h · **Requisitos:** R4 (acceso desde la aplicación web), R8 (validación)

**Referencias:** `01-DISENO.md` §8.3 y §10 (endpoints y `AgentReply`), §13 (límites).

## Parte A · Servicio (`agent/main.py`)

1. `create_app(settings: Settings | None = None, deps: Deps | None = None) -> FastAPI`
   y, al final del módulo, `app = create_app()`. El parámetro `deps` permite a
   los tests y a `run_casos.py` inyectar `FakeModel`, una API simulada u otra
   `VIGIA_API_URL` (caso P6).
2. Endpoints de §10:
   - `POST /agente/mensaje` (multipart): valida `text` (1–1000) y `thread_id`
     (32 hex; si falta, se genera). **Si el hilo está pausado → 409 antes de
     guardar el video.** Guarda el video con `UploadStore` (400 extensión,
     413 tamaño) y llama `service.send_message`.
   - `POST /agente/decision` (JSON): `thread_id` + campos de `HumanDecision`. 409 si no hay pausa.
   - `GET /agente/incidentes?period=week`.
   - `GET /agente/pendiente?thread_id=`: `{paused, draft}`; el borrador sale del
     interrupt guardado (`graph.get_state(config).tasks[i].interrupts[0].value`).
   - `GET /agente/salud`: `{agent: "ok", llm_configured, llm_model, vigia_api: {reachable, model_loaded}}`.
3. Igual que la API original: errores de validación como **400** (no 422), con
   `detail` en español.
4. CORS para `http://localhost:5173` y `http://127.0.0.1:5173`.
5. Tests `tests/agent/test_api_agent.py` con `TestClient(create_app(settings, deps))`:
   texto vacío/largo → 400; `thread_id` inválido → 400; `.webm` → 400; mensaje
   con pausa → 409; decisión sin pausa → 409; `correct` sin `label` → 400;
   flujo feliz completo (mensaje con video → `approval_required` → decisión →
   `answer` con `incident_id`); `/agente/pendiente` devuelve el borrador mientras
   hay pausa y `paused: false` después; CORS presente.

Levantar: `uvicorn agent.main:app --port 8001` (con `.venv-agente`).

## Parte B · Frontend

1. **`frontend/src/config.js`**: `export const AGENT_URL = import.meta.env.VITE_AGENT_URL ?? 'http://localhost:8001'`.
2. **`frontend/src/lib/agente.js`** (funciones puras, testeables):
   - `buildMessageForm(text, threadId, file)` → `FormData` (sin poner
     Content-Type a mano, como `useApi.js`);
   - `labelText(label)` → "Confirmado" / "Falsa alarma" / "Dudoso";
   - `segmentText({start, end, max_score})` → "4,0–10,0 s · puntuación 0,81" (coma decimal, `es-BO`);
   - `isAwaitingDecision(reply)`.
   - Tests en `frontend/src/lib/agente.test.js` (vitest).
3. **`frontend/src/composables/useAgente.js`**: `sendMessage`, `decide`,
   `incidents`, `pending`, `health`, con el mismo manejo de errores que `useApi.js`
   (mensaje claro si el servicio no responde, `detail` del 4xx). Guarda el
   `thread_id` en `sessionStorage` dentro de `try/catch` y ofrece `newThread()`.
4. **`frontend/src/components/DraftCard.vue`**: muestra cámara, modo (con aviso
   si es exterior), video, duración, tramos señalados, `model_reason` y el
   resumen editable; selector de etiqueta (para corregir), nota, casilla
   "Avisar al encargado" y tres botones: **Aprobar · Corregir · Rechazar**.
5. **`frontend/src/tabs/AsistenteTab.vue`**:
   - encabezado con el estado del agente y de la API (de `/agente/salud`);
   - al montarse, si hay `thread_id` guardado, consulta `/agente/pendiente` y
     muestra la tarjeta si hay una pausa;
   - lista de mensajes (operador / asistente); las respuestas con análisis
     muestran la insignia del veredicto (`badge` de `vigia.css`) y los tramos;
   - las respuestas `approval_required` muestran `DraftCard`; mientras tanto el
     cuadro de texto queda deshabilitado con el aviso "Decide sobre el reporte para seguir";
   - `kind="error"` con estilo de aviso, sin perder la conversación;
   - barra inferior: texto (máx. 1000), adjuntar video (`.mp4,.avi,.mov`),
     enviar, "Nueva conversación";
   - debajo de cada respuesta, en pequeño: `registro r_xxxx` (sirve para mostrar
     el log en la defensa);
   - (recortable) tabla de incidentes de la semana desde `/agente/incidentes`.
6. **`frontend/src/App.vue`**: agregar `['asistente', 'Asistente']` al arreglo
   `tabs` y `<AsistenteTab v-show="view === 'asistente'"/>`. No cambiar las
   otras pestañas.
7. Reutilizar clases de `vigia.css` (`tab-content`, `section-heading`, `card`,
   `badge`, `muted`); estilos nuevos solo los mínimos, al final de `vigia.css`
   o con `<style scoped>`.

## Criterios de terminado

- [ ] `pytest tests/agent -q` y `cd frontend && npm test` en verde
- [ ] `npm run build` sin errores
- [ ] Con los tres procesos encendidos (API :8000, agente :8001, Vue :5173), en
      la pestaña Asistente: los casos P1→P2→P3, P4, P5 y P8 de `03-PRUEBAS.md`
      funcionan a mano
- [ ] Apagando la API (Ctrl+C en uvicorn) y enviando un video: mensaje claro
      de servicio caído, la conversación sigue; al encenderla y escribir
      "intenta de nuevo", analiza el mismo video
- [ ] Recargar la página con una pausa pendiente: al abrir la pestaña se llama
      `/agente/pendiente` y la tarjeta de aprobación vuelve a aparecer

## Commits sugeridos (rama `feat/agente-web`)

```
feat(agente): servicio fastapi del agente en el puerto 8001
test(agente): endpoints, codigos y cors del servicio
feat(frontend): cliente del agente y utilidades
feat(frontend): tarjeta de aprobacion del borrador
feat(frontend): pestana asistente con chat y video
```

## Prompt para Claude Code

```
Ejecuta la Fase 4 de docs/agente/fases/FASE-4-web.md, primero la Parte A
(servicio + tests) y después la Parte B (frontend).
Contratos en docs/agente/01-DISENO.md §8.3, §10 y §13. En el frontend sigue
los patrones existentes (useApi.js, config.js, clases de vigia.css) y no
modifiques las otras pestañas. No toques api/.
Rama feat/agente-web. Al final: pytest tests/agent -q, npm test y npm run build.
Dime cómo levantar los tres procesos y qué probar a mano. Propón commits y
ESPERA mi OK.
```
