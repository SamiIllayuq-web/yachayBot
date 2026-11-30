"""Diagnostica la llamada del agente a MiniMax.

Reproduce la peticion que hace `web.agente.ModeloHTTP` con el proveedor
minimax y muestra el error real (codigo HTTP y cuerpo), en vez de
convertirlo todo en `modelo_no_disponible`.

Uso: python -m scripts.diagnosticar_agente_minimax
"""

import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from scripts.probar_minimax import leer_clave  # noqa: E402

URL = "https://api.minimax.io/v1/chat/completions"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "resumir_historial",
            "description": "Obtiene conteos y ejemplos con ID del periodo y tema.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }
]


def main() -> int:
    import requests

    clave = leer_clave()
    if not clave:
        print("Sin clave.")
        return 1

    cuerpo = {
        "model": "MiniMax-M3",
        "messages": [
            {
                "role": "system",
                "content": "Eres un agente docente. Usa la herramienta disponible.",
            },
            {"role": "user", "content": json.dumps({"solicitud": "Resume las consultas"})},
        ],
        "tools": TOOLS,
        "max_tokens": 2400,
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }

    try:
        r = requests.post(URL, json=cuerpo, headers=cabeceras, timeout=(5, 90))
    except requests.RequestException as error:
        print(f"ERROR de conexion: {error!r}")
        return 1

    print(f"HTTP {r.status_code}")
    print(f"Content-Type: {r.headers.get('Content-Type')}")
    cuerpo_respuesta = r.text
    print("Cuerpo (primeros 900 caracteres):")
    print(cuerpo_respuesta[:900])

    if r.status_code == 200:
        try:
            datos = r.json()
            mensaje = datos["choices"][0]["message"]
            print()
            print("tool_calls:", json.dumps(mensaje.get("tool_calls"), ensure_ascii=False)[:400])
            print("content:", str(mensaje.get("content"))[:300])
        except (ValueError, KeyError, IndexError, TypeError) as error:
            print(f"No se pudo leer la respuesta: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
