# Fase 5 · Pruebas y evidencias

**Objetivo:** los 8 casos de `03-PRUEBAS.md` corridos contra el sistema real
(API real con el modelo del primer parcial + Gemini real), con su log de
evidencia y la matriz generada por un script, no escrita a mano.

**Tiempo:** 2 h · **Requisitos:** R12 (≥ 5 casos con entrada, esperado, observado y registro)

## Tareas

1. **Videos:** confirmar los clips elegidos en la Fase 0, copiarlos a
   `data/casos/` y calcular su sha256.
2. **`docs/agente/casos.json`:** los 8 casos con el formato de `03-PRUEBAS.md`
   §3 (completar los sha256).
3. **`scripts/run_casos.py`:**
   - lee `.env` y `casos.json`; verifica los sha256 (si no coinciden, se detiene);
   - crea un `AGENT_DATA_DIR` y un `AGENT_LOG_DIR` **temporales y vacíos**;
   - comprueba que la API real responde (`/health` con `model_loaded: true`)
     antes de empezar, salvo para los casos con `env` propio;
   - por caso: `TestClient(create_app(load_settings(**overrides)))` (P6 usa
     `VIGIA_API_URL=http://localhost:8999`); manda los pasos; si el caso tiene
     `continue_thread_of`, reutiliza el `thread_id` de ese caso;
   - lee del JSONL de cada ejecución la ruta y las herramientas llamadas, y
     consulta la bitácora para saber si se creó un incidente y con qué etiqueta;
   - compara con `expected` campo por campo; un caso **cumple** solo si todos
     los campos coinciden;
   - copia cada JSONL a `docs/agente/evidencias/<id>.jsonl` (si un caso tiene
     dos ejecuciones, `<id>-1.jsonl`, `<id>-2.jsonl`);
   - escribe `docs/agente/matriz.md` (tabla de `03-PRUEBAS.md` §5, con el texto
     real de la respuesta del agente recortado a 160 caracteres) y
     `docs/agente/evidencias/resumen.json` (fecha, sha del commit, `GEMINI_MODEL`,
     versiones de prompts, casos que cumplen / total);
   - termina con código 1 si algún caso no cumple.
4. **`pytest.ini`:** registrar el marcador `integracion` (`markers = integracion: usa la API real`).
5. **(Opcional) `tests/agent/test_integracion.py`:** `analyze_video` contra la
   API real con `tests/fixtures/sample_video.mp4`; se salta si la API no responde.
6. **Correr y revisar:** `python scripts/run_casos.py`. Abrir cada evidencia y
   verificar a ojo que el log cuenta la historia correcta (ruta, herramientas,
   resultados, errores).
7. **Si un caso no cumple:** no editar la matriz. Diagnosticar en el log:
   - clasificación equivocada → mejorar el prompt como `router_v2.md`, anotar en
     `02-DECISIONES.md` y volver a correr **todos** los casos;
   - veredicto distinto del esperado → el clip no sirve: usar la alternativa y
     actualizar `casos.json`.
8. **Capturas para el informe:** pestaña Asistente en P1 (tarjeta de
   aprobación), P2 (incidente registrado), P5 (fuera de alcance) y P6 (servicio caído).

## Criterios de terminado

- [ ] `python scripts/run_casos.py` termina con 8/8 casos que cumplen
- [ ] `docs/agente/matriz.md` y `docs/agente/evidencias/*.jsonl` en el repo
- [ ] Ningún archivo de evidencia contiene la clave de Gemini (`grep -r AIza docs/agente/evidencias` vacío)
- [ ] Las capturas están en `docs/agente/img/`

## Commits sugeridos (rama `feat/agente-casos`)

```
test(agente): casos reproducibles del enunciado
feat(agente): script que corre los casos y arma la matriz
docs(agente): evidencias y matriz de pruebas
```

## Prompt para Claude Code

```
Ejecuta la Fase 5 de docs/agente/fases/FASE-5-pruebas.md.
Los casos y el formato están en docs/agente/03-PRUEBAS.md. El script debe
comparar lo observado con lo esperado leyendo los JSONL y la bitácora; nunca
se completa la matriz a mano. Usa create_app(settings, deps) de agent/main.py
para el caso P6 (VIGIA_API_URL a un puerto sin servicio).
Rama feat/agente-casos. Escribe el script y casos.json; yo lo corro con la API
y Gemini reales y te paso la salida. Propón commits y ESPERA mi OK.
```
