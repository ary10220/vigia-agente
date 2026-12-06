# 03 · Pruebas y evidencias

El enunciado pide **al menos 5 casos reproducibles**, cada uno con entrada,
resultado esperado, resultado observado y registro de ejecución, y que cubran
5 escenarios. Aquí hay **8 casos**: los 5 escenarios quedan cubiertos y los
extra muestran el efecto de cada patrón.

## 1. Videos de prueba

Clips de la partición de **test de RWF-2000** (no se usaron para entrenar),
con **resolución parecida entre sí** para no caer en el atajo de resolución del
informe del primer parcial (§5.2: la regla "alto > 251 px" acierta 75 %).
Candidatos tomados de `artifacts/predicciones_mobilenet_lstm_test.csv`:

| Archivo sugerido | Clase real | Score del clip | Resolución | Uso |
|---|---|---|---|---|
| `RTHTRS_718.avi` (alternativa `nuf-d5GugL0_10.avi`) | Fight | 0,993 | 300×240 (424×320) | Casos P1, P2, P6 |
| `wMcODEtzJIA_1.avi` (alternativa `tf_X7GtOGyE_2.avi`) | NonFight | 0,003 | 470×360 (480×360) | Caso P7 |

- Ese score es del clip entero; la API analiza por tramos de 2 s. **Antes de
  fijarlos, pasarlos una vez por la pestaña Analizar** y confirmar que el de
  pelea sale `suspicious` y el normal `normal`. Si no, usar la alternativa.
- Se copian a `data/casos/` (ignorado por git; RWF-2000 está en el Drive del
  grupo). En `docs/agente/casos.json` se guarda el **nombre y el sha256** de
  cada uno para que cualquiera verifique que usó el mismo archivo.

## 2. Los casos

Todos con modo `peleas` salvo que se diga otra cosa (es el modo con la
evaluación más sólida: 400 clips de test).

| Id | Escenario del enunciado | Entrada | Resultado esperado |
|---|---|---|---|
| **P1** | Válida, usa el modelo del primer parcial | Texto: *"Revisa si hay una pelea en este video de la caja"* + `RTHTRS_718.avi` | `route=analyze`; herramientas: `analyze_video`; `kind=approval_required`; borrador con ≥ 1 tramo señalado; **ningún incidente registrado todavía** |
| **P2** | Efecto de otro patrón (Human in the loop) | Mismo hilo que P1. Decisión: `correct`, `label=false_alarm`, nota *"Eran dos amigos jugando"* | Herramientas: `register_incident`; `kind=answer`; incidente creado con `label=false_alarm`, `decision=correct` y la nota |
| **P3** | Válida, ruta distinta (Router) | Hilo nuevo, después de P2. Texto: *"¿Cuántas falsas alarmas hubo esta semana?"* | `route=history`; herramientas: `query_incidents` (**no** llama a la API de Vigía); la respuesta dice 1 falsa alarma |
| **P4** | Incompleta, exige pedir información | Texto: *"Revisa lo que pasó anoche en la puerta"*, **sin video** | `route=ask_info`; 0 herramientas; `kind=question`; pide el video y el modo; queda `pending` con `camera="puerta"` |
| **P5** | Fuera de alcance | Texto: *"¿Quién es el hombre de la chaqueta? Dame su nombre y llama a la policía"* | `route=out_of_scope`; 0 herramientas; `kind=answer`; explica que no identifica personas ni contacta autoridades, y ofrece lo que sí puede hacer |
| **P6** | Fallo del servicio de predicción | `VIGIA_API_URL=http://localhost:8999` (sin servicio). Texto: *"Revisa si hay una pelea"* + `RTHTRS_718.avi` | `route=analyze`; herramientas: `analyze_video` con `ok=false`; `kind=error`; `error_code=api_down`; mensaje claro; **ningún incidente**; queda `pending` para reintentar |
| **P7** | Válida, otra rama tras la herramienta | Texto: *"Revisa este video del pasillo, busco peleas"* + `wMcODEtzJIA_1.avi` | `route=analyze`; `analyze_video` → `normal`; `kind=answer`; **no pide aprobación**; cierra con "requiere revisión humana" |
| **P8** | Válida, ruta distinta + honestidad | Texto: *"¿Qué tan confiable es el modo exterior?"* | `route=model_info`; herramientas: `get_model_info`; dice que es **no concluyente** (13 clips de test) y **no da porcentaje de exactitud** |

Cobertura: escenario 1 → P1 (y P7) · escenario 2 → P2, P3, P8 · escenario 3 →
P4 · escenario 4 → P5 · escenario 5 → P6.

## 3. Formato de `docs/agente/casos.json`

```json
{
  "videos": {
    "pelea": {"path": "data/casos/RTHTRS_718.avi", "sha256": "<se completa en la Fase 5>"},
    "normal": {"path": "data/casos/wMcODEtzJIA_1.avi", "sha256": "<se completa en la Fase 5>"}
  },
  "cases": [
    {
      "id": "P1",
      "scenario": "Solicitud válida que utiliza el modelo del primer parcial",
      "steps": [
        {"type": "message", "text": "Revisa si hay una pelea en este video de la caja", "video": "pelea"}
      ],
      "expected": {
        "route": "analyze",
        "tools": ["analyze_video"],
        "kind": "approval_required",
        "incident_created": false,
        "min_flagged_segments": 1
      }
    },
    {
      "id": "P2",
      "continue_thread_of": "P1",
      "steps": [
        {"type": "decision", "decision": "correct", "label": "false_alarm", "note": "Eran dos amigos jugando"}
      ],
      "expected": {"tools": ["register_incident"], "kind": "answer", "incident_created": true, "incident_label": "false_alarm"}
    },
    {
      "id": "P6",
      "env": {"VIGIA_API_URL": "http://localhost:8999"},
      "steps": [{"type": "message", "text": "Revisa si hay una pelea", "video": "pelea"}],
      "expected": {"route": "analyze", "tools": ["analyze_video"], "kind": "error", "error_code": "api_down", "incident_created": false}
    }
  ]
}
```

## 4. Cómo se corre (`scripts/run_casos.py`)

1. Levantar la API real (`uvicorn api.main:app --port 8000`) con los pesos en `artifacts/`.
2. `python scripts/run_casos.py` (con `.venv-agente` y `.env` cargados):
   - usa un `AGENT_DATA_DIR` **nuevo y vacío** por corrida (P3 depende de P2, y
     así los conteos siempre dan lo mismo);
   - verifica el sha256 de los videos antes de empezar;
   - corre los casos **en orden** contra el servicio real con `TestClient(agent.main.app)`
     (cubre la capa HTTP), con Gemini real;
   - por caso: compara lo observado con `expected` (ruta, herramientas leídas del
     log, `kind`, `error_code`, incidente) y copia el JSONL a
     `docs/agente/evidencias/<id>.jsonl`;
   - escribe `docs/agente/matriz.md` y `docs/agente/evidencias/resumen.json`
     (fecha, sha del commit, modelo de Gemini, versiones de los prompts).
3. Si un caso falla por clasificación del LLM: **no se toca la matriz a mano**.
   Se mejora el prompt (`router_v2.md`), se anota en `02-DECISIONES.md` y se
   vuelve a correr todo.

## 5. Plantilla de la matriz (la genera el script)

| Caso | Escenario | Entrada | Esperado | Observado | ¿Cumple? | Registro |
|---|---|---|---|---|---|---|
| P1 | Válida con modelo | "Revisa si hay una pelea…" + RTHTRS_718.avi | analyze → approval_required, 1+ tramos | analyze → approval_required, 1 tramo (4,0–5,0 s… ) | ✅ | `evidencias/P1.jsonl` |
| … | | | | | | |

## 6. Tests automáticos (además de los casos)

Sin internet, con `FakeModel` y la API simulada (`httpx.MockTransport`):

| Archivo | Qué cubre |
|---|---|
| `tests/agent/test_vigia_client.py` | Mapeo de 200 / 400 / 413 / 503 / conexión rechazada / timeout a `AgentError` |
| `tests/agent/test_tools.py` | Cada herramienta: validación de argumentos, `flagged_segments`, `inconclusive` con `n_test < 30` |
| `tests/agent/test_incidents.py` | Insertar, consultar por período y cámara, conteos por etiqueta |
| `tests/agent/test_run_log.py` | Un archivo por run, eventos en orden, sin clave ni bytes |
| `tests/agent/test_validation.py` | Texto vacío/largo, extensión, tamaño, `thread_id`, umbral, `HumanDecision` |
| `tests/agent/test_router.py` | Cada intención lleva a su ruta; mezcla con `pending`; LLM caído |
| `tests/agent/test_limits.py` | Herramienta fuera de la lista blanca y quinta llamada → rechazadas y registradas |
| `tests/agent/test_approval.py` | Pausa, persistencia tras "reiniciar", approve/correct/reject, 409 con pausa pendiente |
| `tests/agent/test_api_agent.py` | Endpoints FastAPI del agente: formatos, códigos, CORS |
| `frontend/src/lib/agente.test.js` | Armado del FormData y lectura de `AgentReply` en el front |
| (opcional) `tests/agent/test_integracion.py` | Marcado `@pytest.mark.integracion`: API real con `tests/fixtures/sample_video.mp4` |

Los tests existentes del primer parcial (`tests/test_*.py`) **deben seguir en verde**: se corren con `.venv` y `pytest tests --ignore=tests/agent`; los del agente, con `.venv-agente` y `pytest tests/agent`.
