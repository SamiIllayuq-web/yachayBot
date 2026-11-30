"""Comprueba si la clave de MiniMax sirve para el agente y el STT.

MiniMax expone una API compatible con OpenAI en
https://api.minimax.io/v1/chat/completions. Este script la interroga con la
clave de MINIMAX_API_KEY y dice si responde, sin imprimir la clave.

Uso: python -m scripts.probar_minimax
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# La clave puede venir del entorno o del archivo de credenciales de Hermes.
CANDIDATOS = [
    BASE_DIR / "clave.txt",
    Path.home() / ".hermes" / ".env",
]


def leer_clave() -> str:
    """Lee la clave sin imprimirla.

    Prioridad: variable de entorno, luego `clave.txt` del proyecto (que
    puede traer el formato `proveedor=clave`), luego el `.env` de Hermes.
    """
    clave = os.environ.get("MINIMAX_API_KEY", "").strip()
    if clave:
        return clave

    # clave.txt admite "clave" a secas o "proveedor=clave".
    clave_txt = BASE_DIR / "clave.txt"
    if clave_txt.exists():
        contenido = clave_txt.read_text(encoding="utf-8", errors="ignore").strip()
        if contenido:
            if "=" in contenido:
                proveedor, _, valor = contenido.partition("=")
                if proveedor.strip().lower() == "minimax":
                    return valor.strip()
            else:
                return contenido

    for ruta in CANDIDATOS[1:]:
        if not ruta.exists():
            continue
        for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
            if linea.strip().startswith("MINIMAX_API_KEY="):
                valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
                if valor:
                    return valor
    return ""


def main() -> int:
    import requests

    clave = leer_clave()
    if not clave:
        print("No se encontro MINIMAX_API_KEY.")
        print("Busque en: " + ", ".join(str(c) for c in CANDIDATOS))
        return 1

    print(f"Clave encontrada ({len(clave)} caracteres).")

    url = "https://api.minimax.io/v1/chat/completions"
    modelo = os.environ.get("MINIMAX_MODELO", "MiniMax-M3")
    cuerpo = {
        "model": modelo,
        "messages": [{"role": "user", "content": "Responde solo: OK"}],
        "max_completion_tokens": 64,
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }

    try:
        r = requests.post(url, json=cuerpo, headers=cabeceras, timeout=(5, 60))
    except requests.RequestException as error:
        print(f"ERROR de conexion: {error}")
        return 1

    print(f"HTTP {r.status_code}")
    if r.status_code != 200:
        print(r.text[:400])
        return 1

    datos = r.json()
    try:
        mensaje = datos["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        print("Respuesta con forma inesperada:")
        print(str(datos)[:400])
        return 1

    texto = (mensaje.get("content") or "").strip()
    razon = (mensaje.get("reasoning_content") or "").strip()
    print(f"Modelo: {modelo}")
    print(f"Respuesta: {texto[:200]!r}")
    if razon:
        print(f"(razonamiento: {len(razon)} caracteres)")
    print("OK: MiniMax responde con la API compatible de OpenAI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
