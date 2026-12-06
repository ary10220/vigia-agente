"""Prueba de humo: verifica la clave de Gemini y la salud de la API de Vigia.

Pasos:
1. Carga las variables de .env.
2. Lista los modelos Flash disponibles con la clave de Google.
3. Si GEMINI_MODEL esta vacio, sugiere el mas reciente y termina.
4. Si esta lleno, envia un mensaje corto y mide la latencia.
5. Llama a GET /health de la API y muestra si el modelo esta cargado.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

# Cargar .env desde la raiz del proyecto
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv

load_dotenv(_ROOT / ".env")


def _listar_modelos_flash() -> list[dict]:
    """Consulta los modelos de Gemini y filtra los Flash con generateContent."""
    from google import genai

    api_key = os.getenv("GOOGLE_API_KEY", "")
    if not api_key:
        print("ERROR: GOOGLE_API_KEY esta vacia en .env")
        sys.exit(1)

    client = genai.Client(api_key=api_key)
    modelos = []
    for model in client.models.list():
        # Filtrar modelos Flash que soporten generacion de contenido
        name = model.name or ""
        actions = [a.value if hasattr(a, "value") else str(a)
                   for a in (model.supported_actions or [])]
        if "generateContent" in actions and "flash" in name.lower():
            modelos.append({"name": name, "display": model.display_name or name})
    return modelos


def _probar_modelo(model_name: str) -> None:
    """Envia un mensaje de prueba al modelo y mide la latencia."""
    from google import genai

    api_key = os.getenv("GOOGLE_API_KEY", "")
    client = genai.Client(api_key=api_key)

    print(f"\nProbando {model_name}...")
    try:
        inicio = time.time()
        response = client.models.generate_content(
            model=model_name,
            contents="Responde en una linea: que es un agente de IA?",
        )
        latencia = (time.time() - inicio) * 1000
        texto = response.text.strip() if response.text else "(sin respuesta)"
        print(f"  Respuesta ({latencia:.0f} ms): {texto}")
    except Exception as e:
        # Modelos descontinuados devuelven 404; lo mostramos sin explotar
        print(f"  ERROR al probar el modelo: {e}")
        print("  Cambia GEMINI_MODEL en .env por otro de la lista de arriba.")


def _verificar_api() -> None:
    """Llama a GET /health de la API de Vigia y muestra el resultado."""
    import httpx

    url = os.getenv("VIGIA_API_URL", "http://localhost:8000")
    print(f"\nVerificando API en {url}/health ...")
    try:
        resp = httpx.get(f"{url}/health", timeout=5)
        data = resp.json()
        cargado = data.get("model_loaded", False)
        device = data.get("device", "?")
        modelo = data.get("model", "?")
        estado = "CARGADO" if cargado else "NO CARGADO"
        print(f"  Modelo: {modelo} | Dispositivo: {device} | Estado: {estado}")
    except httpx.ConnectError:
        print(f"  La API no responde en {url}. Asegurate de que este corriendo.")
    except Exception as e:
        print(f"  Error al conectar: {e}")


def main() -> None:
    """Punto de entrada del script de prueba de humo."""
    print("=== Prueba de humo del agente ===\n")

    # Paso 1: listar modelos Flash
    print("Buscando modelos Flash disponibles...")
    modelos = _listar_modelos_flash()

    if not modelos:
        print("No se encontraron modelos Flash. Revisa tu clave de API.")
        sys.exit(1)

    print(f"Modelos Flash encontrados ({len(modelos)}):")
    for m in modelos:
        print(f"  - {m['name']}  ({m['display']})")

    # Paso 2: verificar o sugerir GEMINI_MODEL
    gemini_model = os.getenv("GEMINI_MODEL", "").strip()
    if not gemini_model:
        # Sugerir el ultimo de la lista (suele ser el mas reciente)
        sugerido = modelos[-1]["name"]
        print(f"\nGEMINI_MODEL esta vacio. Sugerencia: {sugerido}")
        print(f"Ponlo en .env como: GEMINI_MODEL={sugerido}")
        # No probar el modelo ni la API si no esta configurado
        return

    # Paso 3: probar el modelo configurado
    _probar_modelo(gemini_model)

    # Paso 4: verificar la API
    _verificar_api()

    print("\n=== Prueba de humo completada ===")


if __name__ == "__main__":
    main()
