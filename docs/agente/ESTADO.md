# Estado del proyecto final

> Se actualiza al cerrar cada fase, en el mismo PR. Si este archivo y otro
> documento no coinciden, manda este archivo.

**Actualizado:** 2026-12-06 · **Fase actual:** 6 (en curso)

| Fase | Estado | Rama / PR | Notas |
|---|---|---|---|
| 0 · Preparación | ✅ | `feat/agente-base` | Smoke test OK, API OK, Gemini OK |
| 1 · Herramientas, bitácora y registro | ✅ | `feat/agente-herramientas` | 5 herramientas, log JSONL, IncidentStore |
| 2 · Router y especialistas | ✅ | `feat/agente-router` | Grafo LangGraph, router + 6 nodos |
| 3 · Human in the loop | ✅ | `feat/agente-aprobacion` | interrupt(), approve/correct/reject |
| 4 · Servicio web y pestaña | ✅ | `feat/agente-web` | FastAPI :8001, AsistenteTab, 105+28 tests |
| 5 · Pruebas y evidencias | ✅ | `feat/agente-casos` | 8/8 casos cumplen, Gemini 3.5 Flash Lite |
| 6 · Entrega y defensa | 🟡 | `docs/agente-entrega` | README, informe, defensa |
| 7 · ReAct (opcional) | ⬜ | `feat/agente-react` | |

⬜ sin empezar · 🟡 en curso · ✅ cerrada

## Datos a completar en la Fase 0

- Python usado: 3.12.10
- `GEMINI_MODEL` elegido: models/gemini-3.5-flash-lite
- Límites de la capa gratuita (pedidos/minuto, pedidos/día): (anotar desde AI Studio)
- Clip de pelea elegido: Robbery005_x264.mp4 → suspicious (2 tramos, max 0,55)
- Clip normal elegido: Normal_Videos_006_x264.mp4 → normal

## Decisiones nuevas o cambios

(Anotar aquí y en `02-DECISIONES.md` con fecha.)

## Pendientes / bloqueos

- Anotar limites de la capa gratuita de Gemini desde AI Studio
- Capturas para el informe (P1 tarjeta aprobacion, P2 incidente, P5 fuera de alcance, P6 servicio caido)
