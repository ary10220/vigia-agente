# Informe técnico: Vigía Asistente (proyecto final)

**Materia:** Tópicos y Programación Avanzada · UAGRM · **Autora:** Ariany Claure ·
**Fecha:** [COMPLETAR] · **Repo:** https://github.com/ary10220/vigia-agente ·
**Versión base:** `base-primer-parcial` (`0bd7507`) · **Versión entregada:** `v1.0-agente`

## 1. Caso de uso

- **Tarea:** [de 00-ANALISIS §1]
- **Entrada:** [texto + video; límites]
- **Resultado verificable:** [veredicto real, tramos, incidente con número, log]
- **Alcance:** [qué no hace]

## 2. Flujo del agente

[Diagrama Mermaid de 01-DISENO §2, actualizado al código final]

Arquitectura: [tabla de procesos de 01-DISENO §1]

## 3. Patrones de diseño

### 3.1 Router y especialistas
- **Por qué:** [pedidos de naturaleza distinta…]
- **Dónde interviene:** `agent/graph.py::router` (clasificación con Gemini,
  `agent/prompts/router_vX.md`), `choose_route` (reglas en código), nodos
  especialistas y `ROUTE_TOOLS` en `agent/tools.py`.
- **Evidencia:** casos [P1, P3, P4, P5, P8].

### 3.2 Human in the loop
- **Por qué:** [lema del producto; registrar o avisar tiene consecuencias…]
- **Dónde interviene:** `agent/graph.py::prepare_draft`, `approval` (`interrupt`),
  `register`, `notify`; `agent/service.py::decide`; `DraftCard.vue`.
- **Evidencia:** casos [P1, P2].

### 3.3 Tool use (base)
[Las 5 herramientas, contratos y la llamada real a `POST /predict`.]

## 4. Límites, validación y registro

[Tabla de 01-DISENO §13; formato del log de §12 con un ejemplo real de `docs/agente/evidencias/`.]

## 5. Matriz de pruebas

[Copiar `docs/agente/matriz.md`. Indicar fecha, commit, modelo de Gemini y
versión de prompts de `evidencias/resumen.json`.]

## 6. Limitaciones

- Heredadas del modelo: [cifras de docs/informe.md §5.2 y §5.4, tal cual].
- Propias del agente: [cuota de Gemini, la clasificación puede fallar con
  frases raras, notificación simulada, sin análisis en vivo].

## 7. Uso de asistentes de inteligencia artificial

[COMPLETAR: qué asistentes, para qué (plan, código, tests, redacción), qué
revisé y modifiqué yo, y cómo verifiqué (tests, casos reales). Los commits
hechos con asistencia llevan la línea `Co-Authored-By`.]

## Referencias

[RWF-2000, ASHEN, LangGraph, Gemini API — con enlaces verificados]
