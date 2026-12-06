# 02 · Decisiones

Cada decisión dice qué se eligió, qué se descartó y por qué. Sirven para el
informe y para responder preguntas en la defensa. Si alguna cambia, se anota
aquí con fecha; no se borra la anterior.

| Id | Decisión | Descartado | Por qué |
|---|---|---|---|
| D01 | **Repo nuevo `vigia-agente` con todo el historial de Security** y etiqueta `base-primer-parcial` en `0bd7507` | Fork (GitHub no permite hacer fork de un repo propio); trabajar en Security (es del equipo); repo desde cero (se pierde la base) | Cumple "identificar la versión del proyecto base" y "historial de autoría" del enunciado: los commits del equipo quedan antes de la etiqueta y los propios después |
| D02 | **El agente es un servicio aparte** (puerto 8001, `.venv-agente`) que llama a la API por HTTP | Importar las funciones de `api/` dentro del agente | Es "exponer el servicio original como herramienta" en sentido literal; evita choques con torch 2.3 / numpy 1.26; permite probar de verdad el caso "la API se cae" |
| D03 | **Patrones: Router y especialistas + Human in the loop.** Tool use como base | Prompt chaining + RAG (no hay manual que recuperar en este dominio); Planning/Plan-and-Execute (las tareas son cortas, un plan sería artificial); Paralelización (una GPU/CPU, inferencias en serie) | El router resuelve que hay pedidos de naturaleza distinta (analizar, historial, confiabilidad, indebidos). Human in the loop es el lema del producto: "Vigía señala, tu equipo decide". Los dos actúan en el mismo caso de uso |
| D04 | **LLM: Gemini Flash vía Google AI Studio**, nombre del modelo en `.env`, temperatura 0 | API de Claude u OpenAI (de pago, aparte de la suscripción); modelo local con Ollama (compite con el modelo de video por la GPU) | Capa gratuita, soporta salida estructurada, integración oficial con LangChain. El nombre del modelo no se fija en código porque Google los renueva |
| D05 | **LangGraph 1.2 + `SqliteSaver`** | Bucle propio en Python; LangChain AgentExecutor | Grafo explícito = el diagrama del informe es el código. `interrupt()` y la persistencia de la pausa vienen hechos y se verificaron con un prototipo |
| D06 | **El LLM clasifica y redacta; el código valida, elige herramientas y ejecuta** | Dejar que el LLM llame herramientas libremente (function calling abierto) | Límites verificables: lista blanca por ruta, contador, ids que el LLM nunca toca. Es lo que pide "acotar las llamadas a herramientas" |
| D07 | **Después de `analyze_video`, la decisión es determinista** según el veredicto de la API | Que el LLM decida si hay incidente | El veredicto ya es la salida del modelo del primer parcial; dejar que el LLM lo reinterprete podría contradecirlo. La decisión del LLM está en el router (pedir información / ejecutar / responder), que es lo que exige el enunciado |
| D08 | **Bitácora propia en SQLite** | Reutilizar el historial del frontend | Ese historial vive en `localStorage` del navegador: el servidor no puede consultarlo |
| D09 | **Notificación simulada** (tabla `notifications` + log) | Correo o Telegram real | Sin credenciales extra ni riesgo de enviar avisos reales en la demo; demuestra igual el efecto de la aprobación |
| D10 | **Límites:** ≤ 4 herramientas y ≤ 2 llamadas al LLM por turno; texto ≤ 1000; video ≤ 100 MB; timeouts | Sin límites | Requisito del enunciado; además protege la cuota gratuita |
| D11 | **Log JSONL por ejecución** | Solo `logging` a consola | Cada caso de prueba queda con su archivo de evidencia; se puede reproducir y adjuntar |
| D12 | **Borrar el video tras un análisis exitoso**; conservarlo si la API falló | Guardarlos | Privacidad (videos de personas reales) y permite "intenta de nuevo" tras una caída |
| D13 | **Caso "fallo del servicio" reproducible** apuntando `VIGIA_API_URL` a un puerto sin servicio (y también apagando uvicorn en la demo) | Simularlo solo con mocks | Es un fallo real de conexión, no un `if` de prueba |
| D14 | **No modificar `api/`** | Agregar endpoints a la API | La API es el servicio "original"; tocarla mezclaría las entregas |
| D15 | **Lenguaje prudente** en todas las respuestas ("tramo señalado para revisión", "requiere revisión humana", "no concluyente" si `n_test < 30`) | Afirmar "se detectó un robo" | Coherente con el informe del primer parcial: los modelos no superan a la línea base de resolución |
| D16 | **Tests sin internet** con `FakeModel` y `httpx.MockTransport`; pruebas reales solo en `run_casos.py` | Tests contra Gemini real | Tests rápidos, gratis y deterministas; la evidencia real queda en los casos |
| D17 | **Python 3.11 o 3.12** | 3.10 | `langchain-google-genai` 4.5.4 exige ≥ 3.11 y torch 2.3.1 llega hasta 3.12 |
| D19 | **Gemini 3.5 Flash Lite** (`models/gemini-3.5-flash-lite`) | `gemini-3.5-flash` (503, saturado), `gemini-2.5-flash` (404, deprecado para cuentas nuevas) | El único Flash disponible y estable a 2026-12-06. Soporta salida estructurada. `flash-lite` ignora `temperature` (fijo), aceptable para clasificación |
| D18 | Modo sin valor por defecto: **si el operador no lo dice, se pregunta** | Asumir "peleas" | Cada modo responde a otra pregunta (pelea vs. robo/asalto, interior vs. exterior); asumir sería esconder una decisión. Además cubre el caso de prueba "solicitud incompleta" |
