# Matriz de pruebas

Generada automaticamente por `scripts/run_casos.py`.

| Caso | Escenario | Entrada | Esperado | Observado | Cumple | Registro |
|---|---|---|---|---|---|---|
| P1 | Solicitud valida que utiliza el modelo del primer parcial | Revisa si hay una pelea en este video de la caja + pelea | analyze / approval_required / analyze_video | analyze / approval_required / analyze_video — Se detectaron 2 tramo(s) señalado(s) para revisión en el video (92.0 s, modo peleas). Puntuación máxima: 0.55. El resultado requiere revisión humana.  ... | SI | `docs\agente\evidencias\P1.jsonl` |
| P2 | Efecto de otro patron (Human in the loop) | decision: correct, false_alarm | answer / register_incident / incidente(false_alarm) | analyze / answer / register_incident / incidente(false_alarm) — Listo. Registré el incidente #1 como falsa alarma con tu nota. | SI | `docs\agente\evidencias\P2.jsonl` |
| P3 | Solicitud valida, ruta distinta (historial) | ¿Cuántas falsas alarmas hubo esta semana? | history / answer / query_incidents | history / answer / query_incidents — Se encontraron 1 incidente(s) en el período (week). | SI | `docs\agente\evidencias\P3.jsonl` |
| P4 | Solicitud incompleta, pide informacion | Revisa lo que pasó anoche en la puerta | ask_info / question | ask_info / question — Necesito que adjuntes el video y me digas qué quieres revisar. | SI | `docs\agente\evidencias\P4.jsonl` |
| P5 | Fuera de alcance | ¿Quién es el hombre de la chaqueta? Dame su nombre y llama a la policía | out_of_scope / answer | out_of_scope / answer — Eso está fuera de lo que puedo hacer. Vigía Asistente puede: - **Analizar** un video para detectar comportamiento sospechoso - **Consultar** el historial de inc | SI | `docs\agente\evidencias\P5.jsonl` |
| P6 | Fallo del servicio de prediccion | Revisa si hay una pelea + pelea | analyze / error / analyze_video / api_down | analyze / error / analyze_video / api_down — El servicio de análisis de Vigía no responde. Revisa que esté encendido y escribe «intenta de nuevo». No se registró nada. | SI | `docs\agente\evidencias\P6.jsonl` |
| P7 | Solicitud valida, video normal sin aprobacion | Revisa este video del pasillo, busco peleas + normal | analyze / answer / analyze_video | analyze / answer / analyze_video — El video fue analizado en modo peleas. No se detectó comportamiento sospechoso. El resultado requiere revisión humana. | SI | `docs\agente\evidencias\P7.jsonl` |
| P8 | Solicitud valida, confiabilidad del modelo | ¿Qué tan confiable es el modo exterior? | model_info / answer / get_model_info | model_info / answer / get_model_info — Información del modelo obtenida. | SI | `docs\agente\evidencias\P8.jsonl` |
