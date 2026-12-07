#!/usr/bin/env python3
"""Mide por que el 3b no cita, aislando la forma del contenido de la herramienta.

POR QUE
  El agente local falla con 502 `sin_citas`: el modelo responde sin
  ninguna referencia [ID n]. Con una muestra PEQUEÑA (2 registros) las
  produce; con la muestra real (30 registros) no. La hipotesis: el modelo
  se distrae con el volumen y deja de copiar los IDs.

  Este script mide la misma llamada con distintas formas del contenido de
  la herramienta, para saber cual es la que hace que cite:
    A: la real (30 registros, 4 campos cada uno)
    B: la real pero sin el campo `fecha`
    C: solo 5 registros
    D: la real, pero con los IDs destacados al principio de cada linea

  Cada variante se repite N veces: una muestra no prueba nada.

Uso:
    .venv/bin/python scripts/medir_citas_3b.py --modelo qwen2.5:3b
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


def variantes(muestra: list, conteos: list) -> dict:
    """Las cuatro formas del contenido de la herramienta."""
    return {
        "A: la real (30 registros)": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": muestra,
        },
        "B: sin el campo fecha": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": [
                {k: v for k, v in r.items() if k != "fecha"} for r in muestra
            ],
        },
        "C: solo 5 registros": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": muestra[:5],
        },
        "D: IDs al principio de la linea": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": [
                {
                    "id": r["id"],
                    "referencia": f"[ID {r['id']}]",
                    "tema": r["tema"],
                    "pregunta": r["pregunta"][:120],
                }
                for r in muestra
            ],
        },
        "E: sin fecha + 8 registros + referencia": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": [
                {
                    "id": r["id"],
                    "referencia": f"[ID {r['id']}]",
                    "tema": r["tema"],
                    "pregunta": r["pregunta"][:120],
                }
                for r in muestra[:8]
            ],
        },
        "F: sin fecha + 8 registros (id plano)": {
            "total": len(muestra),
            "conteos_por_tema": conteos,
            "muestra": [
                {k: v for k, v in r.items() if k != "fecha"} for r in muestra[:8]
            ],
        },
    }


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--modelo", default="qwen2.5:3b")
    analizador.add_argument("--repeticiones", type=int, default=3)
    argumentos = analizador.parse_args()

    import requests

    from web.agente import SYSTEM_OLLAMA, TOOLS

    base = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")

    from almacen.repositorio import RepositorioInteracciones
    from almacen.sesiones import sesion_datos

    with sesion_datos() as sesion:
        repositorio = RepositorioInteracciones(sesion)
        muestra = repositorio.muestra(limite=30)
        conteos = repositorio.conteo_por_tema()

    print(f"Modelo: {argumentos.modelo}")
    print(f"Muestra: {len(muestra)} registros, {len(conteos)} temas\n")

    for etiqueta, contenido in variantes(muestra, conteos).items():
        citas_totales = 0
        con_citas = 0
        for _ in range(argumentos.repeticiones):
            mensajes = [
                {"role": "system", "content": SYSTEM_OLLAMA},
                {
                    "role": "user",
                    "content": (
                        "Tarea: informe.\n"
                        "Solicitud del docente: Resume las consultas de los "
                        "estudiantes y que temas necesitan refuerzo.\n"
                        "Los filtros ya estan aplicados por el programa: no "
                        "tienes que pasarlos a la herramienta, que no acepta "
                        "parametros."
                    ),
                },
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "resumir_historial",
                                "arguments": {},
                            },
                        }
                    ],
                },
                {
                    "role": "tool",
                    "content": json.dumps(contenido, ensure_ascii=False),
                },
            ]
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
            try:
                respuesta = requests.post(
                    f"{base}/api/chat", json=cuerpo, timeout=300
                )
                if respuesta.status_code != 200:
                    print(f"  ERROR HTTP {respuesta.status_code}: {respuesta.text[:200]}")
                    continue
                texto = respuesta.json()["message"].get("content", "") or ""
            except Exception as error:  # noqa: BLE001
                print(f"  ERROR: {error}")
                continue

            citas = PATRON_CITA.findall(texto)
            citas_totales += len(citas)
            if citas:
                con_citas += 1

        print(
            f"{etiqueta:.<40} {con_citas}/{argumentos.repeticiones} con citas "
            f"({citas_totales} en total)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
