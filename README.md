# Detector de Comportamiento Sospechoso en Cámaras de Seguridad

Proyecto académico (Tópicos y Programación Avanzada, UAGRM, 8vo semestre):
sistema que analiza fragmentos de video de cámaras de seguridad y clasifica
si contienen comportamiento sospechoso (peleas, forcejeos, asaltos) o
actividad normal.

## Stack

- **Modelo:** MobileNetV2 pre-entrenado (ImageNet) como extractor de
  features + BiLSTM para la componente temporal. Transfer learning.
- **Entrenamiento:** PyTorch 2.3, torchvision.
- **Preprocesamiento:** OpenCV + NumPy. Se extraen 16 frames espaciados
  uniformemente por clip.
- **Backend:** FastAPI + Uvicorn.
- **Frontend:** Vue 3 + Vite.

## Estructura del repo

```
.
├── data/              # Datasets (contenido ignorado por git, ver data/README.md)
├── src/
│   ├── preprocessing/ # Extraccion y normalizacion de frames
│   └── models/        # Definicion del modelo y entrenamiento
├── api/               # Servicio FastAPI
├── frontend/          # Cliente Vue
├── notebooks/         # Exploracion y prototipos
├── tests/             # pytest
├── artifacts/         # Pesos entrenados (ignorados por git)
└── docs/              # Documentacion adicional
```

## Notebooks

| Notebook | Contenido |
|---|---|
| `01_explore_dataset.ipynb` | Metadatos de un video y muestreo de 16 frames. |
| `02_eda_datasets.ipynb` | EDA de los datasets: clases, integridad, duración, fps, resolución. Necesita los videos en `data/raw/`. |
| `03_comparar_frames.ipynb` | Comparación de 8, 16 y 32 frames (cobertura y costo). Lee la tabla que genera el 02 en `data/processed/`, así que se ejecuta después. |

## Instalación

> _Pendiente de completar en la fase 2._

Pasos aproximados:

```bash
# 1. Clonar
git clone <url-del-repo>
cd security

# 2. Entorno virtual
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

# 3. Dependencias
pip install -r requirements.txt
```

> **Versión de Python:** usar 3.10–3.12. `requirements.txt` fija
> `torch==2.3.1`, que no tiene instalador para Python 3.13/3.14. Con una versión
> más nueva de Python hay que instalar un torch más reciente (en la máquina de
> Grageda, con Python 3.14 y torch 2.14 en CPU, los tests pasan).

Para los notebooks de EDA hacen falta los videos en `data/raw/` (ver
[`data/README.md`](data/README.md)) y ejecutarlos en orden: 02 y luego 03.

## API

```bash
uvicorn api.main:app --reload
```

Abrir http://localhost:8000/docs para probar los endpoints desde el navegador.

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | Estado de la API, si hay modelo entrenado (`model_loaded`) y `device` |
| GET | `/metrics` | Métricas de test de `artifacts/metrics_<modelo>.json` |
| POST | `/predict` | Video en el campo `file` (+ `threshold` opcional): veredicto y timeline por tramos de 2 s |
| POST | `/predict/clip` | Igual, solo entre `start_sec` y `end_sec` |
| GET | `/preprocessing_demo?video_id=...` | Los 16 frames extraídos de un video ya analizado, en base64 |

- Carga `artifacts/model_mobilenet_lstm.pt` (otro modelo con `MODEL_NAME=resnet_lstm`).
  Si no existe, arranca con pesos random y `/health` responde `model_loaded: false`.
- Rechaza con 400 un video vacío, que no sea `.mp4`/`.avi`/`.mov` o un umbral fuera de
  [0, 1]; con 413 uno de más de 100 MB o 2 minutos; con 415 un cuerpo que no sea multipart.

## Proyecto final: Vigia Asistente

Desde la etiqueta [`base-primer-parcial`](../../compare/base-primer-parcial...main)
(commit `0bd7507`), este repo es individual (Ariany) y contiene el proyecto
final de Topicos: **Vigia Asistente**, un agente de IA que usa la API del primer
parcial como herramienta. El operador escribe en lenguaje natural y adjunta un
video; el agente decide que hacer, analiza el video con el modelo real, arma un
borrador de incidente y solo lo registra si una persona lo aprueba. Informe
tecnico completo en [`docs/agente/informe.md`](docs/agente/informe.md).

### Requisitos

- Python 3.11 o 3.12
- Node 20+
- Pesos `.pt` del primer parcial en `artifacts/`
- Clave de [Google AI Studio](https://aistudio.google.com) (`GOOGLE_API_KEY`)

### Instalacion

```bash
# 1. Entorno de la API (primer parcial)
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. Entorno del agente (sin torch)
python -m venv .venv-agente
# Windows: .venv-agente\Scripts\activate | Linux: source .venv-agente/bin/activate
pip install -r agent/requirements.txt

# 3. Frontend
cd frontend && npm install && cd ..
```

### Configuracion

```bash
# Copiar y editar el .env
cp .env.example .env
# Completar GOOGLE_API_KEY y GEMINI_MODEL (ej: models/gemini-3.5-flash-lite)

# Frontend (opcional, los valores por defecto funcionan en localhost)
# cp frontend/.env.local.example frontend/.env.local
```

### Ejecucion (tres terminales)

```bash
# 1 · API del primer parcial (.venv)
uvicorn api.main:app --port 8000

# 2 · Agente (.venv-agente)
uvicorn agent.main:app --port 8001

# 3 · Frontend
cd frontend && npm run dev     # http://localhost:5173/#asistente
```

### Pruebas

```bash
# Tests del primer parcial (.venv)
pytest tests --ignore=tests/agent

# Tests del agente (.venv-agente) — sin internet
pytest tests/agent

# Tests del frontend
cd frontend && npm test

# Casos reproducibles con la API y Gemini reales
python scripts/run_casos.py
```

### Consola interactiva

```bash
# Con Gemini real
python -m agent.cli

# Sin clave (modelo falso para explorar el flujo)
python -m agent.cli --fake
```

### Donde esta cada cosa

| Archivo / carpeta | Responsabilidad |
|---|---|
| `agent/graph.py` | Grafo LangGraph: router, especialistas, aprobacion |
| `agent/tools.py` | 5 herramientas + `run_tool` (lista blanca, limite) |
| `agent/service.py` | `AgentService`: `send_message()` y `decide()` |
| `agent/main.py` | Servicio FastAPI del agente (puerto 8001) |
| `agent/prompts/` | Prompts del router y del compositor |
| `frontend/src/tabs/AsistenteTab.vue` | Pestana del asistente en Vue |
| `api/` | API del primer parcial (sin cambios) |
| `docs/agente/` | Analisis, diseno, decisiones, pruebas, informe |
| `tests/agent/` | 105 tests del agente (sin internet) |
| `scripts/run_casos.py` | Ejecuta los 8 casos y genera la matriz |

## Equipo

Ver [`CONTRIBUCIONES.md`](CONTRIBUCIONES.md) para el detalle del aporte
de cada integrante.

- P1 — Ariany Claure
- P2 — Lorgio
- P3 — Diego
- P4 — Grageda

## Convenciones

- Reglas de código, Git y commits en [`CLAUDE.md`](CLAUDE.md).
- Commits en formato Conventional Commits (en español, título ≤60 chars).
- Nunca pushear directo a `main`: siempre PR desde una rama `feat/*` o
  `fix/*`.
