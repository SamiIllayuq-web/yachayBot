#!/usr/bin/env python3
"""Diagnostica por que el agente local falla con `sin_citas`.

QUE HACE
  Reproduce el ciclo del agente contra Ollama, ronda por ronda, y muestra:
  - Que devuelve el modelo en cada ronda (texto y tool_calls).
  - Si inventa argumentos para la herramienta.
  - Si la respuesta final trae las citas [ID n].

  El agente devuelve 502 `sin_citas` cuando la respuesta final no trae
  ninguna referencia entre corchetes. Este script dice EN QUE RONDA se
  rompe: si el modelo nunca llama a la herramienta, no hay IDs que citar;
  si la llama pero no devuelve texto, el problema es otro.

Uso:
    .venv/bin/python scripts/diagnostico_citas_locales.py
    .venv/bin/python scripts/diagnostico_citas_locales.py --modelo qwen2.5:7b
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

PATRON_CITA = re.compile(r"\[ID\s+\d+\]")


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--modelo", default="qwen2.5:3b")
    analizador.add_argument("--rondas", type=int, default=4)
    argumentos = analizador.parse_args()

    os.environ["OLLAMA_MODELO"] = argumentos.modelo
    os.environ["YACHAYBOT_AGENT_PROVIDER"] = "ollama"

    import requests

    from web.agente import TOOLS, SYSTEM_OLLAMA

    base = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")

    # El historial real: 25 filas, con sus IDs.
    from almacen.repositorio import RepositorioInteracciones
    from almacen.sesiones import sesion_datos

    with sesion_datos() as sesion:
        repositorio = RepositorioInteracciones(sesion)
        resumen = repositorio.resumen()
        muestra = repositorio.muestra(limite=5)
        recientes = repositorio.recientes(limite=5)

    ids = [f["id"] for f in recientes]
    print(f"Modelo      : {argumentos.modelo}")
    print(f"Total filas : {resumen['total']}")
    print(f"IDs reales  : {ids}")
    print(f"Muestra     : {len(muestra)} registros")
    print()

    mensajes = [
        {"role": "system", "content": SYSTEM_OLLAMA},
        {
            "role": "user",
            "content": (
                "Tarea: informe.\n"
                "Solicitud del docente: Resume las consultas de los estudiantes "
                "y que temas necesitan refuerzo.\n"
                "Los filtros ya estan aplicados por el programa: no tienes que "
                "pasarlos a la herramienta, que no acepta parametros."
            ),
        },
    ]

    for ronda in range(1, argumentos.rondas + 1):
        cuerpo = {
            "model": argumentos.modelo,
            "messages": mensajes,
            "tools": TOOLS,
            "stream": False,
            "options": {
                "num_ctx": 8192,
                "repeat_penalty": 1.1,
                "top_p": 0.9,
                "num_predict": 3000,
            },
            "keep_alive": "-1s",
        }
        peticion = requests.post(
            f"{base}/api/chat", json=cuerpo, timeout=300
        )
        if peticion.status_code != 200:
            print(f"Ronda {ronda}: HTTP {peticion.status_code} -> {peticion.text[:300]}")
            return 1

        datos = peticion.json()
        mensaje = datos.get("message", {})
        texto = mensaje.get("content", "") or ""
        llamadas = mensaje.get("tool_calls") or []

        print(f"--- Ronda {ronda} ---")
        print(f"  finish_reason : {datos.get('done_reason')}")
        print(f"  texto         : {len(texto)} caracteres")
        print(f"  tool_calls    : {len(llamadas)}")
        for llamada in llamadas:
            funcion = llamada.get("function", {})
            argumentos_llamada = funcion.get("arguments")
            print(f"    -> {funcion.get('name')}({argumentos_llamada})")
            if argumentos_llamada not in (None, "", "{}"):
                print(f"       ! inventa argumentos: {argumentos_llamada}")
        if texto:
            print(f"  texto (200)   : {texto[:200]}")
            citas = PATRON_CITA.findall(texto)
            print(f"  citas [ID n]  : {len(citas)} -> {citas[:8]}")
            sin_corchetes = re.findall(r"(?<!\[)\bID\s+\d+\b(?!\])", texto)
            if sin_corchetes:
                print(f"  ! ID sin corchetes: {sin_corchetes[:8]}")
        print()

        if not llamadas:
            print("El modelo NO llamo a la herramienta: no hay IDs que citar.")
            print("Si el texto tampoco trae [ID n], el agente devuelve sin_citas.")
            return 1

        # Se responde a la herramienta como el agente real.
        mensajes.append(mensaje)
        mensajes.append(
            {
                "role": "tool",
                "content": json.dumps(
                    {
                        "total": resumen["total"],
                        "conteos_por_tema": [
                            {"tema": f["tema"], "cantidad": f["cantidad"]}
                            for f in repositorio_conteo()
                        ],
                        "muestra": recientes,
                    },
                    ensure_ascii=False,
                ),
            }
        )

    return 0


def repositorio_conteo() -> list:
    """El conteo por tema de la base (para el contenido de la herramienta)."""
    from almacen.repositorio import RepositorioInteracciones
    from almacen.sesiones import sesion_datos

    with sesion_datos() as sesion:
        return RepositorioInteracciones(sesion).conteo_por_tema()


if __name__ == "__main__":
    raise SystemExit(main())
