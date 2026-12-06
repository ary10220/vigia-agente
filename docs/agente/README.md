# Vigía Asistente — paquete de fases del proyecto final

Proyecto final de Tópicos y Programación Avanzada (UAGRM): un **agente de IA**
dentro de Vigía, la aplicación del primer parcial (detección de peleas y riesgo
en video).

Este paquete es el plan completo, verificado contra el código real del repo
`ary10220/Security` (último commit del primer parcial: `0bd7507`, 3 nov 2026).
Las piezas técnicas delicadas (pausa para aprobación de LangGraph, persistencia
en SQLite, salida estructurada de Gemini) se probaron con un prototipo antes de
escribir las fases.

## Orden de lectura

| Archivo | Para qué |
|---|---|
| `00-ANALISIS.md` | Qué pide el enunciado, qué hay en el repo base, qué cambia, riesgos y la matriz requisito → fase → evidencia |
| `01-DISENO.md` | Arquitectura, diagrama, rutas, herramientas, contratos, bitácora, log, límites y mensajes de error |
| `02-DECISIONES.md` | Las decisiones tomadas y por qué (sirven para responder preguntas en la defensa) |
| `03-PRUEBAS.md` | Los casos de prueba reproducibles y cómo se genera la matriz |
| `ESTADO.md` | Lista de control por fase. Se actualiza al cerrar cada fase |
| `fases/FASE-0…FASE-6` | Una fase por archivo: objetivo, tareas, archivos, tests, criterios de terminado, commits y el prompt para Claude Code |
| `fases/FASE-7-opcional-react.md` | Solo si sobra tiempo |
| `prompts/PROMPT-INICIAL.md` | El primer mensaje para Claude Code |
| `plantillas/` | Sección para CLAUDE.md, esqueleto del informe y guion de la defensa |
| `enunciado.md` | El enunciado tal cual |

## Cómo usarlo

1. Haz la **Fase 0** a mano (crear el repo nuevo y la etiqueta; son comandos de git).
2. Copia esta carpeta al repo nuevo como `docs/agente/` (sin el `README.md` de
   arriba si prefieres; da igual).
3. Abre Claude Code en la raíz del repo y pega `prompts/PROMPT-INICIAL.md`.
4. Para cada fase siguiente, pega el bloque **"Prompt para Claude Code"** de su archivo.
5. Al cerrar cada fase: tests en verde → revisas el diff → OK → commit → PR → merge
   → actualizas `ESTADO.md`.

## Calendario sugerido (2 días)

| Cuándo | Fases | Horas |
|---|---|---|
| Día 1 (tarde) | 0 Preparación · 1 Herramientas | 3–4 h |
| Día 1 (noche) / Día 2 (mañana) | 2 Router · 3 Human in the loop | 5 h |
| Día 2 (tarde) | 4 Web · 5 Pruebas | 5 h |
| Día 2 (noche) | 6 Entrega y ensayo de la defensa | 2 h |

Si el tiempo se acaba, el orden de recorte está en `00-ANALISIS.md` §6.
