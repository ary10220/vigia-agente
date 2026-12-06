# Prompt inicial para Claude Code

Pégalo en Claude Code abierto en la raíz de `vigia-agente`, **después** de
hacer a mano las tareas 0.1 a 0.5 de la Fase 0 (repo, API, frontend, clave,
entorno) y de copiar este paquete a `docs/agente/`.

---

```
Hola. Este repo es Vigía, mi primer parcial de Tópicos y Programación Avanzada
(detección de peleas y riesgo en video: FastAPI en api/, Vue 3 en frontend/,
MobileNetV2 + BiLSTM). La versión base está etiquetada como base-primer-parcial
(commit 0bd7507). Desde ahí el repo es individual: voy a construir el PROYECTO
FINAL, un agente de IA llamado "Vigía Asistente".

Todo el plan ya está hecho y revisado en docs/agente/. Antes de escribir
código, lee en este orden:
1. docs/agente/enunciado.md (lo que pide el docente)
2. docs/agente/00-ANALISIS.md (requisitos, repo base, riesgos, trazabilidad)
3. docs/agente/01-DISENO.md (arquitectura, grafo, contratos, límites)
4. docs/agente/02-DECISIONES.md
5. docs/agente/03-PRUEBAS.md
6. docs/agente/ESTADO.md y docs/agente/fases/FASE-0-preparacion.md
7. CLAUDE.md, README.md, api/main.py, api/modes.py, api/schemas.py,
   frontend/src/App.vue y frontend/src/composables/useApi.js

Reglas para todo el proyecto:
- El plan manda. Si encuentras algo en el código que contradiga el plan o una
  mejor forma de hacerlo, NO lo cambies por tu cuenta: dímelo, lo decidimos y
  se anota en 02-DECISIONES.md.
- No modificar api/ (D14).
- Las reglas de CLAUDE.md: comentarios y docstrings en español (Google style),
  type hints, nombres en inglés, textos para el usuario en español.
- Una rama por fase (el nombre está en cada fase), Conventional Commits cortos
  (≤ 60 caracteres), un commit por cambio lógico. NUNCA commitees, pushees ni
  hagas merge sin mi OK. Nunca a main.
- Nunca leer, imprimir ni commitear el contenido de .env.
- Al terminar cada fase: corre los tests, muéstrame los archivos tocados, el
  resultado de los tests y lo que debo probar a mano, propón los commits y
  espera mi OK. Después actualiza docs/agente/ESTADO.md en el mismo PR.

TAREA DE AHORA: la parte de la Fase 0 que te toca (tareas 0.6 y 0.7):
- scripts/agent_smoke.py según la tarea 0.6;
- agregar a CLAUDE.md la sección de docs/agente/plantillas/CLAUDE-seccion-agente.md
  sin borrar nada de lo anterior;
- .gitignore: .venv-agente/, agent_data/, logs/, data/casos/;
- .env.example (01-DISENO.md §14), agent/__init__.py, agent/requirements.txt
  (versiones de la Fase 0), agent/prompts/ y tests/agent/__init__.py.

Antes de empezar, dime en 5 líneas qué entendiste del proyecto y si ves algún
problema en el plan. Luego haz la tarea en la rama feat/agente-base y espera mi OK.
```

---

## Para las fases siguientes

Pega el bloque "Prompt para Claude Code" del archivo de cada fase. Si la
conversación se hizo muy larga, abre una nueva y empieza con:

```
Retomamos el proyecto final. Lee CLAUDE.md (sección "Proyecto final"),
docs/agente/ESTADO.md y docs/agente/fases/FASE-N-....md. Después ejecuta esa fase.
```
