## Proyecto final: agente (individual)

> Sección agregada el 6-12-2026. Lo de arriba describe el primer parcial
> (trabajo en grupo) y sigue vigente para `api/`, `src/` y `frontend/`.

Desde la etiqueta `base-primer-parcial` (commit `0bd7507`), este repo es
**individual** (Ariany) y contiene el proyecto final de Tópicos: **Vigía
Asistente**, un agente de IA que usa la API del primer parcial como herramienta.

- **Fuente de verdad:** `docs/agente/` → `00-ANALISIS.md`, `01-DISENO.md`,
  `02-DECISIONES.md`, `03-PRUEBAS.md`, `ESTADO.md` y `fases/`. Si `ESTADO.md` y
  otro documento no coinciden, manda `ESTADO.md`.
- **Patrones:** Router y especialistas + Human in the loop (Tool use como base).
- **Código del agente:** `agent/` (servicio FastAPI en el puerto 8001, entorno
  `.venv-agente` sin torch). Frontend: pestaña `frontend/src/tabs/AsistenteTab.vue`.
- **No modificar `api/`** (es el servicio original; D14). Si algo parece
  necesitarlo, preguntar primero.
- **LLM:** Gemini (`GOOGLE_API_KEY` y `GEMINI_MODEL` en `.env`). El LLM clasifica
  y redacta; el código valida, elige herramientas y ejecuta. El LLM nunca
  recibe videos, `upload_id`, rutas ni la clave.
- **Tests:** `pytest tests/agent` con `.venv-agente` (sin internet: `FakeModel` +
  `httpx.MockTransport`); los del primer parcial con `.venv` y
  `pytest tests --ignore=tests/agent`.
- **Mismas reglas de código y de Git de arriba:** comentarios y docstrings en
  español, type hints, nombres en inglés, una rama por fase, Conventional
  Commits cortos, un commit por cambio lógico, nunca push a `main`, nunca
  commitear sin el OK de Ariany.
- Nunca commitear `.env`, `agent_data/`, `logs/` ni `data/casos/`.
- Lenguaje prudente en todo texto para el usuario: "tramo señalado para
  revisión", "requiere revisión humana"; nunca afirmar que hubo un delito.
