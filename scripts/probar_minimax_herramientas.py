"""Comprueba que MiniMax sirve para las dos cosas que necesita YACHAYBOT.

El agente docente depende de que el modelo llame a la herramienta
`resumir_historial`: si el proveedor no devuelve `tool_calls`, el agente
no puede funcionar. Y la Unidad III necesita embeddings: si no hay, hay
que buscar otro proveedor para esa parte.

Uso: python -m scripts.probar_minimax_herramientas
"""

import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))
from scripts.probar_minimax import leer_clave  # noqa: E402

URL_CHAT = "https://api.minimax.io/v1/chat/completions"
URL_EMBEDDINGS = "https://api.minimax.io/v1/embeddings"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "resumir_historial",
            "description": "Resume el historial de interacciones del robot.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]


def probar_herramientas(clave: str) -> bool:
    """Comprueba si el modelo sabe pedir la herramienta."""
    import requests

    cuerpo = {
        "model": os.environ.get("MINIMAX_MODELO", "MiniMax-M3"),
        "messages": [
            {"role": "system", "content": "Usa siempre la herramienta disponible."},
            {"role": "user", "content": "Resume el historial de consultas."},
        ],
        "tools": TOOLS,
        "tool_choice": "auto",
        "max_completion_tokens": 512,
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }
    try:
        r = requests.post(URL_CHAT, json=cuerpo, headers=cabeceras, timeout=(5, 90))
    except requests.RequestException as error:
        print(f"  ERROR de conexion: {error}")
        return False

    print(f"  HTTP {r.status_code}")
    if r.status_code != 200:
        print("  " + r.text[:300])
        return False

    datos = r.json()
    try:
        mensaje = datos["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        print("  Forma inesperada: " + str(datos)[:300])
        return False

    llamadas = mensaje.get("tool_calls") or []
    if llamadas:
        funcion = llamadas[0].get("function", {})
        print(f"  OK: el modelo llamo a '{funcion.get('name')}'")
        print(f"     argumentos: {funcion.get('arguments')}")
        return True

    print("  SIN tool_calls. Contenido devuelto:")
    print("  " + str(mensaje.get("content"))[:250])
    return False


def probar_embeddings(clave: str) -> bool:
    """Comprueba si hay endpoint de embeddings."""
    import requests

    cuerpo = {
        "model": os.environ.get("MINIMAX_EMBED_MODELO", "embo-01"),
        # La API de embeddings de MiniMax usa `texts`, no `input`.
        "texts": ["que hora es", "hola que tal"],
        "type": "db",
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }
    try:
        r = requests.post(URL_EMBEDDINGS, json=cuerpo, headers=cabeceras, timeout=(5, 60))
    except requests.RequestException as error:
        print(f"  ERROR de conexion: {error}")
        return False

    print(f"  HTTP {r.status_code}")
    if r.status_code != 200:
        print("  " + r.text[:300])
        return False

    datos = r.json()
    items = datos.get("data") or []
    if items and isinstance(items[0].get("embedding"), list):
        print(f"  OK: {len(items)} vectores de {len(items[0]['embedding'])} dimensiones")
        return True

    print("  Respuesta sin vectores: " + str(datos)[:300])
    return False


def main() -> int:
    clave = leer_clave()
    if not clave:
        print("No se encontro MINIMAX_API_KEY.")
        return 1

    print("=" * 60)
    print("1) Tool calls (lo que necesita el agente docente)")
    print("=" * 60)
    herramientas = probar_herramientas(clave)

    print()
    print("=" * 60)
    print("2) Embeddings (lo que necesita la Unidad III)")
    print("=" * 60)
    embeddings = probar_embeddings(clave)

    print()
    print("=" * 60)
    print(f"Tool calls: {'SI' if herramientas else 'NO'}")
    print(f"Embeddings: {'SI' if embeddings else 'NO'}")
    print("=" * 60)
    return 0 if herramientas else 1


if __name__ == "__main__":
    raise SystemExit(main())
