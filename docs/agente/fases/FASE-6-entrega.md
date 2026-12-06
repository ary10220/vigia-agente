# Fase 6 · Entrega y defensa

**Objetivo:** dejar el repo listo para que el docente lo instale y lo revise,
el informe técnico breve y la defensa de 2 minutos ensayada, con plan B.

**Tiempo:** 2 h · **Requisitos:** R13, R14, R15

## Tareas

### 6.1 README (sección nueva "Proyecto final: Vigía Asistente")

Agregarla al `README.md` existente, sin borrar lo del primer parcial:

- Qué es (3 líneas) y enlace a `docs/agente/informe.md`.
- **Versión base:** etiqueta `base-primer-parcial` (commit `0bd7507`), con el
  enlace a la comparación en GitHub (`.../compare/base-primer-parcial...main`).
- **Requisitos:** Python 3.11 o 3.12, Node 20+, pesos `.pt` en `artifacts/`,
  clave de Google AI Studio.
- **Instalación** (los dos entornos), **configuración** (`.env` desde
  `.env.example`, `frontend/.env.local` opcional) y **ejecución** (tres
  terminales):
  ```bash
  # 1 · API del primer parcial (.venv)
  uvicorn api.main:app --port 8000
  # 2 · Agente (.venv-agente)
  uvicorn agent.main:app --port 8001
  # 3 · Frontend
  cd frontend && npm run dev     # http://localhost:5173/#asistente
  ```
- **Pruebas:** `pytest tests --ignore=tests/agent` (.venv), `pytest tests/agent`
  (.venv-agente), `npm test`, y `python scripts/run_casos.py` para los casos.
- **Consola:** `python -m agent.cli` (y `--fake` sin clave).
- **Dónde está cada cosa:** tabla corta archivo → responsabilidad.

### 6.2 Informe técnico breve (`docs/agente/informe.md`)

Usar `plantillas/informe-agente.md`. Breve: 3–5 páginas. Debe tener:
1. Caso de uso (tarea, entrada, resultado verificable, alcance).
2. **Diagrama del flujo** (el Mermaid de `01-DISENO.md` §2; GitHub lo dibuja).
3. **Justificación de los patrones** y **dónde interviene cada uno**, con
   archivo y función (`agent/graph.py::router`, `choose_route`, `approval`…).
4. Herramientas, límites y registro.
5. **Matriz de pruebas** (copiar `docs/agente/matriz.md`).
6. Limitaciones (heredadas del modelo y propias del agente).
7. **Declaración de uso de asistentes de IA** (obligatoria si corresponde):
   qué herramienta, para qué partes (plan, código, tests, redacción) y qué
   revisaste tú. Los commits hechos con Claude Code llevan la línea
   `Co-Authored-By`, que coincide con la declaración.

### 6.3 Defensa (2 minutos en total, con preguntas)

- Guion en `plantillas/DEFENSA.md` → copiar a `docs/agente/DEFENSA.md` y ajustarlo.
- Ensayar **con cronómetro** al menos 3 veces. La demo no debe pasar de 60–70 s.
- **Plan B:** grabar la demo completa (P1→P2, P5, P6) en video y tenerlo
  abierto; si algo falla en vivo, se muestra el video sin perder tiempo.
- Antes de entrar: tres procesos encendidos, `/agente/salud` en verde, la
  pestaña Asistente abierta en una conversación nueva, el clip en el escritorio,
  un log de evidencia abierto en el editor, y la cuota de Gemini sin usar en
  los minutos previos.

### 6.4 Cierre del repo

- [ ] Todo en `main` por PR; ninguna rama colgando sin merge
- [ ] `ESTADO.md` actualizado
- [ ] Etiqueta final: `git tag -a v1.0-agente -m "Entrega del proyecto final"` y `git push --tags`
- [ ] (Opcional) Release en GitHub con el enlace al informe
- [ ] Clonar el repo en otra carpeta y seguir el README desde cero: tiene que funcionar

## Lista de control final contra el enunciado

| Enunciado | Dónde se ve | ✔ |
|---|---|---|
| Agente para la app del primer parcial, tarea concreta del dominio | Informe §1 | |
| Caso de uso: tarea, entrada, resultado verificable | Informe §1 | |
| Acceso desde la aplicación web | Pestaña Asistente | |
| Servicio original como herramienta, resultado real en el flujo | `agent/tools.py::analyze_video`, caso P1 | |
| LLM decide pedir información / ejecutar / responder | `router` + `choose_route`, casos P1, P4, P5 | |
| Validación de entradas y límite de herramientas | §13 del diseño, `test_validation.py`, `test_limits.py` | |
| Registro de ruta, herramientas, resultados y errores | `docs/agente/evidencias/*.jsonl` | |
| ≥ 2 patrones, justificados y ubicados | Informe §3 | |
| ≥ 5 casos con entrada, esperado, observado y registro, cubriendo los 5 escenarios | `docs/agente/matriz.md` | |
| Repo individual, versión base, código, autoría, instrucciones | GitHub + README | |
| Informe breve: diagrama, justificación, matriz, declaración de IA | `docs/agente/informe.md` | |
| Defensa de 2 minutos | Ensayada + video de respaldo | |

## Commits sugeridos (rama `docs/agente-entrega`)

```
docs(readme): instalacion y ejecucion del agente
docs(agente): informe tecnico del proyecto final
docs(agente): guion de la defensa
```

## Prompt para Claude Code

```
Ejecuta la Fase 6 de docs/agente/fases/FASE-6-entrega.md.
Redacta la sección del README y docs/agente/informe.md con la plantilla
docs/agente/plantillas/informe-agente.md, usando SOLO datos reales del repo:
la matriz de docs/agente/matriz.md, los nombres reales de archivos y funciones,
y las cifras del primer parcial tal como están en docs/informe.md. No inventes
resultados. Deja la declaración de uso de IA con marcas [COMPLETAR] donde yo
tenga que decir qué revisé. Revisa la lista de control final y dime qué falta.
Rama docs/agente-entrega. Propón commits y ESPERA mi OK.
```
