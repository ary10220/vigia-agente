# Fase 7 (opcional) · ReAct: segunda mirada en resultados dudosos

> Solo si las fases 0–6 están terminadas y sobra tiempo. No es necesaria para
> cumplir el enunciado (ya hay 2 patrones). Si se hace, se agrega como tercer
> patrón en el informe.

**Idea:** cuando el resultado de la API queda en el borde (la puntuación
máxima está a ±0,1 del umbral, o el tramo señalado dura justo alrededor de los
3 s que exige la alerta), el agente **observa** ese resultado y **decide** con
el LLM si conviene una acción más antes de responder:

| Acción | Qué hace | Herramienta |
|---|---|---|
| `finish` | Responder con lo que hay | — |
| `second_look` | Volver a analizar el tramo dudoso **desplazado 1 s**, para que los cortes de 2 s caigan en otro lugar | `POST /predict/clip` con `start_sec`/`end_sec` |
| `compare_peleas` | Si el modo era interior/exterior, comparar con el modo peleas | `POST /predict` con `mode=peleas` |

- Máximo **2 vueltas** (observación → decisión → acción) y siempre dentro del
  límite de 4 herramientas por turno.
- El LLM elige entre esas acciones con salida estructurada
  (`NextAction(action, reason)`); el código valida que la acción esté permitida.
- El veredicto que manda sigue siendo el de la API; la segunda mirada se
  muestra como evidencia adicional en el borrador ("en la segunda mirada, el
  tramo se mantuvo / no se mantuvo").
- Requiere **no borrar el video hasta el final del turno** (ajustar D12).
- Nodos nuevos: `observe` (decisión del LLM) y `act`; arista de vuelta a
  `observe`. Tests: resultado claro → `finish` sin LLM; dudoso → una vuelta; tope de vueltas.

## Prompt para Claude Code

```
Ejecuta la Fase 7 opcional de docs/agente/fases/FASE-7-opcional-react.md.
Solo se activa con resultados dudosos; con resultados claros no llama al LLM.
Mantén el límite de 4 herramientas por turno y máximo 2 vueltas. Ajusta D12 en
02-DECISIONES.md (borrar el video al final del turno). Agrega un caso P9 a
casos.json. Rama feat/agente-react. Propón commits y ESPERA mi OK.
```
