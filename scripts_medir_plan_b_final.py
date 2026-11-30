"""Plan B: la comparacion que decide produccion, con la referencia CORREGIDA.

Mide las tres estrategias sobre la MISMA bateria verificada de
`scripts_medir_plan_b2.py`:

  A — diccionario manual (construido desde el glosario verificado)
  B1 — traduccion con el modelo de texto (MiniMax)
  C — control, sin traducir

La diferencia con `scripts_medir_plan_b.py` y `scripts_medir_plan_b1.py`:
la verdad de referencia esta verificada contra Wiktionary y contra el
corpus oficial del MINEDU, no escrita a mano. La bateria original tenia
referencias falsas (`mikhuy` = comer, no "lavar las manos"), y su
diccionario estaba trucado para encajar con ellas.

Uso:
    python scripts_medir_plan_b_final.py
    MODELO_MINIMAX=MiniMax-M2.5-highspeed python scripts_medir_plan_b_final.py
"""

import json
import os
import sys
from pathlib import Path

import numpy as np
import requests
from fastembed import TextEmbedding

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from scripts_medir_plan_b2 import (  # noqa: E402
    BATERIA,
    MODELO,
    cos,
    traducir_diccionario,
    verificar_bateria,
)

API_URL = "https://api.minimax.io/v1/chat/completions"

SYSTEM_PROMPT = (
    "Traduce del quechua (chanka, Peru) al espanol. Solo la traduccion."
)

# Prompts largos hacen que MiniMax se quede sin tokens razonando: con el
# prompt de una linea ninguna respuesta salio vacia ni cortada (medido:
# 4/4 con `finish_reason: stop` en los 4 casos que antes fallaban).
# Con el prompt largo, 2 de 10 salian vacias (`finish_reason: length`).
# Ver §0.11 del plan.


def leer_clave() -> str:
    clave = os.environ.get("MINIMAX_API_KEY", "").strip()
    if clave:
        return clave
    ruta = BASE_DIR / "clave.txt"
    if ruta.exists():
        contenido = ruta.read_text(encoding="utf-8", errors="ignore").strip()
        if contenido:
            if "=" in contenido:
                proveedor, _, valor = contenido.partition("=")
                if proveedor.strip().lower() == "minimax":
                    return valor.strip()
            return contenido
    return ""


def extraer_traduccion(contenido: str) -> str:
    """Saca la traduccion del `content` de MiniMax.

    MiniMax-M3 razonamiento dentro de `content`, entre `<think>` y
    `</think>`. Sin cortar, se mide el razonamiento.
    """
    texto = contenido.strip()
    if "</think>" in texto:
        texto = texto.rsplit("</think>", 1)[1].strip()
    texto = texto.strip().strip('"').strip()
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    return lineas[-1] if lineas else texto


def traducir_con_modelo(quechua: str, clave: str, modelo: str) -> tuple:
    """Traduce una frase. Devuelve (traduccion, finish_reason)."""
    cuerpo = {
        "model": modelo,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": quechua},
        ],
        "max_completion_tokens": 4096,
        "temperature": 0,
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }
    r = requests.post(API_URL, json=cuerpo, headers=cabeceras, timeout=(5, 120))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    choice = r.json()["choices"][0]
    return (
        extraer_traduccion(choice["message"]["content"]),
        choice.get("finish_reason"),
    )


def main() -> int:
    verificar_bateria()

    clave = leer_clave()
    if not clave:
        print("No se encontro la clave de MiniMax (scripts/configurar_clave.py minimax).")
        return 1

    modelo = os.environ.get("MODELO_MINIMAX", "MiniMax-M2.5-highspeed")
    print("=" * 78)
    print("PLAN B FINAL: comparacion con la referencia VERIFICADA")
    print("=" * 78)
    print(f"Embeddings : {MODELO}")
    print(f"Traduccion: {modelo}")
    print(f"Casos      : {len(BATERIA)}\n")

    embeddings = TextEmbedding(model_name=MODELO)

    def emb(txts):
        return np.array(list(embeddings.embed(txts)))

    vec_ref = emb([r for _, r, _ in BATERIA])

    # Traduccion con el modelo.
    print("Traduciendo con el modelo...")
    traducciones = []
    vacias = 0
    for quechua, _, _ in BATERIA:
        try:
            texto, finish = traducir_con_modelo(quechua, clave, modelo)
        except Exception as error:  # noqa: BLE001
            print(f"  ERROR en {quechua!r}: {error}")
            texto, finish = "", "error"
        if not texto:
            vacias += 1
        traducciones.append((texto, finish))
    print(f"  respuestas vacias: {vacias}\n")

    estrategias = {
        "B1_modelo": [t for t, _ in traducciones],
        "A_diccionario": [traducir_diccionario(q) for q, _, _ in BATERIA],
        "C_sin_traducir": [q for q, _, _ in BATERIA],
    }

    resultados = {}
    for nombre, traduzidas in estrategias.items():
        vec = emb(traduzidas)
        sims = [cos(vec[i], vec_ref[i]) for i in range(len(BATERIA))]
        media = float(np.mean(sims))
        minimo = float(np.min(sims))
        resultados[nombre] = {"media": media, "min": minimo, "sims": sims}
        print(f"{nombre}")
        for (q, ref, _), t, s in zip(BATERIA, traduzidas, sims):
            print(f"   {s:.3f}  {q[:28]:30} -> {t[:44]:46} (ref: {ref})")
        print(f"   MEDIA={media:.3f}  MIN={minimo:.3f}\n")

    print("=" * 78)
    print("RESULTADO")
    print("=" * 78)
    for nombre, valores in resultados.items():
        etiqueta = {"B1_modelo": "modelo", "A_diccionario": "diccionario",
                    "C_sin_traducir": "control (sin traducir)"}[nombre]
        print(f"  {etiqueta:24} media {valores['media']:.3f}  min {valores['min']:.3f}")

    control = resultados["C_sin_traducir"]["media"]
    mejor = max(
        ("B1_modelo", "A_diccionario"),
        key=lambda n: resultados[n]["media"],
    )
    print(f"\n  Ventana sobre el control: {resultados[mejor]['media'] - control:.3f} "
          f"(la estrategia que gana es {mejor})")
    print("  Criterio del plan: media >= 0.60 y minimo >= 0.40")
    cumple = resultados[mejor]["media"] >= 0.60 and resultados[mejor]["min"] >= 0.40
    print(f"  La mejor estrategia {'CUMPLE' if cumple else 'NO CUMPLE'} el criterio.")

    Path("resultado_plan_b_final.json").write_text(
        json.dumps(
            {
                "embeddings": MODELO,
                "traduccion": modelo,
                "bateria": [{"quechua": q, "referencia": r, "fuente": f}
                            for q, r, f in BATERIA],
                "traducciones_modelo": [
                    {"quechua": q, "traduccion": t, "finish_reason": f}
                    for (q, _, _), (t, f) in zip(BATERIA, traducciones)
                ],
                "resultados": {
                    k: {"media": v["media"], "min": v["min"], "sims": v["sims"]}
                    for k, v in resultados.items()
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("\nGuardado en resultado_plan_b_final.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
