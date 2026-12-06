# Guion de la defensa (2 minutos en total, incluidas las preguntas)

Objetivo: hablar ~70 s y dejar ~50 s para preguntas. Ensayar con cronómetro.

## Antes de entrar

- [ ] API :8000, agente :8001 y Vue :5173 encendidos; `/agente/salud` en verde
- [ ] Pestaña **Asistente** abierta en una conversación nueva
- [ ] Clip `RTHTRS_718.avi` a mano (escritorio)
- [ ] En el editor: `agent/graph.py` (en `router`/`choose_route` y en `approval`) y un JSONL de evidencia
- [ ] Video de respaldo de la demo abierto en otra ventana
- [ ] Bitácora vacía o con datos conocidos

## Guion

| Tiempo | Qué digo | Qué muestro |
|---|---|---|
| 0:00–0:10 | "Vigía Asistente: el operador le pide revisar una grabación; el agente usa el modelo de mi primer parcial y documenta el incidente **solo si una persona lo aprueba**." | Pestaña Asistente |
| 0:10–0:40 | "Le pido revisar si hay una pelea en la caja… El agente decidió **analizar** y llamó a la API original: estos tramos y puntuaciones son del modelo MobileNetV2 + BiLSTM. Arma el borrador y **se detiene**. Lo corrijo: falsa alarma." | P1 → tarjeta → Corregir → "incidente #1" |
| 0:40–0:50 | "Si le pido algo indebido, como quién es la persona, se niega sin llamar a ninguna herramienta." | P5 |
| 0:50–1:10 | "Dos patrones. **Router y especialistas**: aquí el LLM clasifica la intención y el código elige el flujo: analizar, historial, confiabilidad, pedir datos o fuera de alcance; cada flujo tiene su lista de herramientas permitidas. **Human in the loop**: aquí el grafo se pausa con `interrupt`; nada se registra sin aprobación. Todo queda en este log: ruta, herramientas, resultados y errores." | `graph.py` y el JSONL |
| 1:10–2:00 | Preguntas | |

Si algo falla en vivo: "Tengo la grabación de la demo" → mostrar el video, sin
intentar arreglar en vivo.

## Preguntas probables (respuestas de 1–2 frases)

- **¿Dónde decide el LLM?** En el router: según el mensaje, decide si pedir
  información (falta el video o el modo), ejecutar una operación permitida
  (analizar, consultar historial o métricas) o responder (ayuda, fuera de alcance).
- **¿Por qué el LLM no decide si hay incidente?** Porque el veredicto ya lo da
  el modelo del primer parcial; si el LLM lo reinterpretara, podría
  contradecirlo. La decisión final es de la persona (D07).
- **¿Qué pasa si se cae la API?** La herramienta devuelve un error tipado, el
  agente responde con un mensaje claro, no registra nada y guarda el pedido para
  "intenta de nuevo" (caso P6).
- **¿Cómo acotas las herramientas?** Lista blanca por ruta y máximo 4 llamadas
  por turno, verificado con tests; el LLM nunca maneja ids ni rutas.
- **¿Y si escribe algo mientras espera la aprobación?** El servicio responde
  409: primero hay que decidir (sin eso, LangGraph descartaría la pausa).
- **¿Dónde está Tool use?** Es la base: las 5 herramientas con argumentos
  validados; `analyze_video` envuelve `POST /predict`.
- **¿Por qué estos patrones y no RAG?** No hay un manual que recuperar en este
  dominio; lo que existe son pedidos de tipo distinto (router) y una decisión
  que debe tomar una persona (human in the loop), que además es el lema de
  Vigía: "Vigía señala, tu equipo decide".
- **¿Por qué Gemini?** Capa gratuita con salida estructurada; el video nunca va
  a Gemini, solo texto.
- **¿El modelo es confiable?** Lo que dice el primer parcial: ~73 % en 400 clips
  de RWF-2000, sin superar a la línea base de resolución; por eso el agente dice
  "tramo señalado para revisión" y el modo exterior se declara no concluyente.
- **¿Es en vivo?** No, analiza videos subidos, como la API original.
