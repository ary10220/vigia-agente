# Guion de la defensa (2 minutos en total, incluidas las preguntas)

Objetivo: hablar ~70 s y dejar ~50 s para preguntas. Ensayar con cronometro.

## Antes de entrar

- [ ] API :8000, agente :8001 y Vue :5173 encendidos; `/agente/salud` en verde
- [ ] Pestana **Asistente** abierta en una conversacion nueva
- [ ] Clip `RTHTRS_718.avi` a mano (escritorio)
- [ ] En el editor: `agent/graph.py` (en `router`/`choose_route` y en `approval`) y un JSONL de evidencia
- [ ] Video de respaldo de la demo abierto en otra ventana
- [ ] Bitacora vacia o con datos conocidos

## Guion

| Tiempo | Que digo | Que muestro |
|---|---|---|
| 0:00-0:10 | "Vigia Asistente: el operador le pide revisar una grabacion; el agente usa el modelo de mi primer parcial y documenta el incidente **solo si una persona lo aprueba**." | Pestana Asistente |
| 0:10-0:40 | "Le pido revisar si hay una pelea en la caja... El agente decidio **analizar** y llamo a la API original: estos tramos y puntuaciones son del modelo MobileNetV2 + BiLSTM. Arma el borrador y **se detiene**. Lo corrijo: falsa alarma." | P1 -> tarjeta -> Corregir -> "incidente #1" |
| 0:40-0:50 | "Si le pido algo indebido, como quien es la persona, se niega sin llamar a ninguna herramienta." | P5 |
| 0:50-1:10 | "Dos patrones. **Router y especialistas**: aqui el LLM clasifica la intencion y el codigo elige el flujo: analizar, historial, confiabilidad, pedir datos o fuera de alcance; cada flujo tiene su lista de herramientas permitidas. **Human in the loop**: aqui el grafo se pausa con `interrupt`; nada se registra sin aprobacion. Todo queda en este log: ruta, herramientas, resultados y errores." | `graph.py` y el JSONL |
| 1:10-2:00 | Preguntas | |

Si algo falla en vivo: "Tengo la grabacion de la demo" -> mostrar el video, sin
intentar arreglar en vivo.

## Preguntas probables (respuestas de 1-2 frases)

- **¿Donde decide el LLM?** En el router: segun el mensaje, decide si pedir
  informacion (falta el video o el modo), ejecutar una operacion permitida
  (analizar, consultar historial o metricas) o responder (ayuda, fuera de alcance).
- **¿Por que el LLM no decide si hay incidente?** Porque el veredicto ya lo da
  el modelo del primer parcial; si el LLM lo reinterpretara, podria
  contradecirlo. La decision final es de la persona (D07).
- **¿Que pasa si se cae la API?** La herramienta devuelve un error tipado, el
  agente responde con un mensaje claro, no registra nada y guarda el pedido para
  "intenta de nuevo" (caso P6).
- **¿Como acotas las herramientas?** Lista blanca por ruta y maximo 4 llamadas
  por turno, verificado con tests; el LLM nunca maneja ids ni rutas.
- **¿Y si escribe algo mientras espera la aprobacion?** El servicio responde
  409: primero hay que decidir (sin eso, LangGraph descartaria la pausa).
- **¿Donde esta Tool use?** Es la base: las 5 herramientas con argumentos
  validados; `analyze_video` envuelve `POST /predict`.
- **¿Por que estos patrones y no RAG?** No hay un manual que recuperar en este
  dominio; lo que existe son pedidos de tipo distinto (router) y una decision
  que debe tomar una persona (human in the loop), que ademas es el lema de
  Vigia: "Vigia senala, tu equipo decide".
- **¿Por que Gemini?** Capa gratuita con salida estructurada; el video nunca va
  a Gemini, solo texto.
- **¿El modelo es confiable?** Lo que dice el primer parcial: ~73 % en 400 clips
  de RWF-2000, sin superar a la linea base de resolucion; por eso el agente dice
  "tramo senalado para revision" y el modo exterior se declara no concluyente.
- **¿Es en vivo?** No, analiza videos subidos, como la API original.
