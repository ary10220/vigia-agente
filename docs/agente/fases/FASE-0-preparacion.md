# Fase 0 · Preparación

**Objetivo:** dejar el repo individual creado, la versión base identificada, la
API y el frontend del primer parcial funcionando, la clave de Gemini probada y
el esqueleto del agente listo. Al terminar no hay lógica del agente todavía.

**Tiempo:** 1 h · **Requisitos que cubre:** R13 (repo, versión base, autoría)

## Antes de empezar

- [ ] `python --version` da **3.11 o 3.12** (D17). Si da 3.10 o 3.13+, instala
      3.12 desde python.org y usa `py -3.12` (Windows) o `python3.12`.
- [ ] Tienes los pesos entrenados en tu máquina: `model_mobilenet_lstm.pt`,
      `model_interior.pt`, `model_exterior.pt` (no están en git).
- [ ] Tienes los clips de RWF-2000 (Drive del grupo, `datasets/`).

## Tareas

### 0.1 Repo nuevo con el historial completo (a mano)

```bash
git clone https://github.com/ary10220/Security vigia-agente   # clon completo, NO --depth
cd vigia-agente
git tag -a base-primer-parcial 0bd7507 -m "Versión base: entrega del primer parcial (3 nov 2026)"
git remote rename origin base
# En GitHub: New repository → "vigia-agente", vacío (sin README, sin .gitignore)
git remote add origin https://github.com/ary10220/vigia-agente.git
git push -u origin main --tags
```

Comprobar: `git rev-list --count main` da 140 o más, y en GitHub aparece la
etiqueta `base-primer-parcial`. Si el docente tiene que ver el repo, hazlo
público o agrégalo como colaborador.

### 0.2 La API del primer parcial funciona

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
# copiar los .pt a artifacts/
uvicorn api.main:app --port 8000
```

- `http://localhost:8000/health` → `"model_loaded": true`
- `http://localhost:8000/modes` → `peleas` e `interior` con `"available": true`
- `pytest` → todo en verde (los tests del primer parcial)

### 0.3 El frontend funciona

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173
```

Pasa los dos clips de `03-PRUEBAS.md` §1 por **Analizar** y anota el veredicto:
el de pelea debe salir sospechoso y el normal, normal. Si no, prueba la
alternativa. Copia los elegidos a `data/casos/`.

### 0.4 Clave de Gemini

1. Entra a https://aistudio.google.com → **Get API key** → crear clave.
2. Crea `.env` en la raíz (ya está en `.gitignore`; **nunca** se commitea):
   ```dotenv
   VIGIA_API_URL=http://localhost:8000
   GOOGLE_API_KEY=<tu clave>
   GEMINI_MODEL=
   AGENT_DATA_DIR=agent_data
   AGENT_LOG_DIR=logs/agente
   MAX_TOOL_CALLS=4
   ```
3. Revisa en AI Studio los límites de la capa gratuita de tu cuenta (pedidos por
   minuto y por día) y anótalos en `ESTADO.md`.

### 0.5 Entorno del agente

```bash
python -m venv .venv-agente
# activar .venv-agente
pip install -r agent/requirements.txt
pip freeze > agent/requirements.lock.txt   # versiones exactas para el informe
```

`agent/requirements.txt` (versiones verificadas el 6-12-2026):

```text
langgraph==1.2.25
langgraph-checkpoint-sqlite==3.1.3
langchain-google-genai==4.5.4
fastapi==0.165.2
uvicorn[standard]==0.55.0
python-multipart==0.0.34
httpx==0.29.0
python-dotenv==1.2.4
pytest==9.2.0
```

### 0.6 Prueba de humo (`scripts/agent_smoke.py`)

Script corto que:
1. carga `.env`;
2. lista los modelos de Gemini disponibles con la clave (`google.genai.Client().models.list()`),
   filtrando los que tienen `"generateContent"` en `supported_actions` y "flash" en el nombre;
3. si `GEMINI_MODEL` está vacío, sugiere el más reciente de esa lista y termina;
4. si está lleno, pide una respuesta de una línea y mide la latencia;
5. llama `GET {VIGIA_API_URL}/health` y muestra `model_loaded`.

Elige el modelo Flash más reciente que aparezca y ponlo en `GEMINI_MODEL`.

### 0.7 Documentación y esqueleto

- Copiar este paquete a `docs/agente/`.
- Agregar a `CLAUDE.md` la sección de `plantillas/CLAUDE-seccion-agente.md`
  **sin borrar** lo del primer parcial.
- Agregar al `.gitignore`: `.venv-agente/`, `agent_data/`, `logs/`, `data/casos/`.
- Crear `.env.example` (sección 14 de `01-DISENO.md`), `agent/__init__.py`,
  `agent/requirements.txt`, `agent/prompts/` vacía y `tests/agent/__init__.py`.

## Criterios de terminado

- [ ] Repo `vigia-agente` en GitHub con historial completo y etiqueta `base-primer-parcial`
- [ ] API: `/health` con `model_loaded: true`; `pytest` del primer parcial en verde
- [ ] Frontend corre y los dos clips de prueba dan el veredicto esperado
- [ ] `scripts/agent_smoke.py` responde con Gemini y ve la API
- [ ] `.env` fuera de git (`git status` no lo muestra)
- [ ] `docs/agente/` y la sección nueva de `CLAUDE.md` subidos

## Commits sugeridos (rama `feat/agente-base`)

```
docs(agente): agregar plan y fases del proyecto final
docs(claude): agregar seccion del agente individual
chore(agente): esqueleto, requirements y .env.example
feat(agente): script de prueba de gemini y la api
```

## Prompt para Claude Code

Usa `prompts/PROMPT-INICIAL.md` (incluye esta fase). Las tareas 0.1 a 0.5 son
tuyas, a mano; Claude Code hace 0.6 y 0.7.
