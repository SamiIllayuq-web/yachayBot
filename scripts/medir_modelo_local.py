#!/usr/bin/env python3
"""Mide la calidad y la latencia del modelo LOCAL frente a la referencia.

QUE MIDE
  - Latencia de la primera respuesta (con el modelo ya cargado) y de las
    siguientes.
  - Si la respuesta esta COMPLETA o si se corta (finish_reason).
  - Si degenera en REPETICION (el defecto medido del 3b en quechua).

COMO SE USA
  .venv/bin/python scripts/medir_modelo_local.py --modelo qwen2.5:3b
  .venv/bin/python scripts/medir_modelo_local.py --modelo qwen2.5:7b
  .venv/bin/python scripts/medir_modelo_local.py --pregunta "..."

Cada pregunta se hace N veces (por defecto 3) porque UNA muestra no
prueba nada: el defecto medido es intermitente.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request

# Las preguntas son del proyecto: mismo tipo de lo que le llega al robot y
# al agente docente. Se miden en espanol (para el agente) y en quechua
# (para el robot), que es donde el 3b fallaba.
PREGUNTAS = [
    (
        "espanol-agente",
        "Un estudiante de cuarto de primaria pregunta: 'como se hace una fraccion "
        "de un medio'. Explica en 3 frases como se le explicaria a un nino de 9 anos.",
    ),
    (
        "espanol-matematica",
        "Tengo 3 canetas y me dan 5 mas. Cuantas canetas tengo? Explica el "
        "razonamiento paso a paso.",
    ),
    (
        "quechua-robot",
        "Imayna sumaqta taqayta yapuyta rini? Kulli, sumaqta apuyniyki.",
    ),
    (
        "quechua-matematica",
        "Hayka ruray kunan? Iskay papata mikhuyta rini.",
    ),
]


def preguntar(base: str, modelo: str, prompt: str, timeout: int = 180) -> dict:
    """Una peticion al modelo local. Devuelve latencia, texto y finish_reason."""
    url = f"{base}/api/chat"
    cuerpo = {
        "model": modelo,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {
            "num_ctx": 8192,
            "repeat_penalty": 1.1,
            "top_p": 0.9,
            "temperature": 0.7,
        },
        "keep_alive": "-1s",
    }
    peticion = urllib.request.Request(
        url,
        data=json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json"},
    )
    inicio = time.time()
    with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
        datos = json.loads(respuesta.read())
    latencia = time.time() - inicio
    mensaje = (datos.get("message") or {}).get("content", "")
    return {
        "latencia_s": round(latencia, 2),
        "texto": mensaje,
        "finish_reason": datos.get("done_reason", ""),
        "tokens": datos.get("eval_count", 0),
        "tokens_por_s": round(datos.get("eval_count", 0) / latencia, 1) if latencia else 0,
    }


def detecta_repeticion(texto: str) -> tuple[bool, str]:
    """Dice si el texto se repite. Devuelve (es_repeticion, fragmento).

    El defecto medido del 3b es literal: la MISMA frase repetida. Se
    comprueba si alguna frase (de 6 palabras o mas) aparece mas de una vez
    de forma consecutiva o en cualquier parte del texto.
    """
    palabras = texto.split()
    if len(palabras) < 12:
        return False, ""
    for tamano in (6, 8, 10):
        for inicio in range(0, len(palabras) - tamano, 2):
            fragmento = " ".join(palabras[inicio:inicio + tamano])
            if texto.count(fragmento) > 1:
                return True, fragmento
    return False, ""


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--modelo", default="qwen2.5:3b")
    analizador.add_argument("--base", default="http://127.0.0.1:11434")
    analizador.add_argument("--repeticiones", type=int, default=3)
    analizador.add_argument("--pregunta", default=None, help="Mide solo esta.")
    analizador.add_argument("--timeout", type=int, default=180)
    argumentos = analizador.parse_args()

    preguntas = PREGUNTAS
    if argumentos.pregunta:
        preguntas = [("personalizada", argumentos.pregunta)]

    print(f"Modelo: {argumentos.modelo}   Base: {argumentos.base}")
    print(f"Repeticiones por pregunta: {argumentos.repeticiones}\n")

    for etiqueta, prompt in preguntas:
        print(f"=== {etiqueta} ===")
        for intento in range(1, argumentos.repeticiones + 1):
            try:
                resultado = preguntar(
                    argumentos.base, argumentos.modelo, prompt, argumentos.timeout
                )
            except Exception as error:  # noqa: BLE001
                print(f"  #{intento} ERROR: {error}")
                continue

            repetido, fragmento = detecta_repeticion(resultado["texto"])
            marca = "REPETICION" if repetido else "ok"
            print(
                f"  #{intento} {resultado['latencia_s']:>6.2f}s "
                f"{resultado['tokens_por_s']:>6.1f} tok/s "
                f"finish={resultado['finish_reason']:<8} {marca}"
            )
            if repetido:
                print(f"       repite: {fragmento!r}")
            if intento == 1:
                texto = resultado["texto"]
                print(f"       texto: {texto[:280]}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
