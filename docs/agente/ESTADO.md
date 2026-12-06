# Estado del proyecto final

> Se actualiza al cerrar cada fase, en el mismo PR. Si este archivo y otro
> documento no coinciden, manda este archivo.

**Actualizado:** 2026-12-06 · **Fase actual:** 0 (completada, pendiente merge)

| Fase | Estado | Rama / PR | Notas |
|---|---|---|---|
| 0 · Preparación | ✅ | `feat/agente-base` | Smoke test OK, API OK, Gemini OK |
| 1 · Herramientas, bitácora y registro | ⬜ | `feat/agente-herramientas` | |
| 2 · Router y especialistas | ⬜ | `feat/agente-router` | |
| 3 · Human in the loop | ⬜ | `feat/agente-aprobacion` | |
| 4 · Servicio web y pestaña | ⬜ | `feat/agente-web` | |
| 5 · Pruebas y evidencias | ⬜ | `feat/agente-casos` | |
| 6 · Entrega y defensa | ⬜ | `docs/agente-entrega` | |
| 7 · ReAct (opcional) | ⬜ | `feat/agente-react` | |

⬜ sin empezar · 🟡 en curso · ✅ cerrada

## Datos a completar en la Fase 0

- Python usado: 3.12.10
- `GEMINI_MODEL` elegido: models/gemini-3.5-flash
- Límites de la capa gratuita (pedidos/minuto, pedidos/día): (anotar desde AI Studio)
- Clip de pelea elegido y veredicto en Analizar: (probar en Fase 5 con los clips de 03-PRUEBAS)
- Clip normal elegido y veredicto en Analizar: (probar en Fase 5 con los clips de 03-PRUEBAS)

## Decisiones nuevas o cambios

(Anotar aquí y en `02-DECISIONES.md` con fecha.)

## Pendientes / bloqueos

- Anotar limites de la capa gratuita de Gemini desde AI Studio
- Probar los 2 clips de prueba en la pestana Analizar (se hara en Fase 5)
