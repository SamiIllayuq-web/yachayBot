"""Plan B1: medir la traduccion quechua -> espanol hecha por el MODELO.

Compara la estrategia que se va a usar en produccion (B1: el modelo de
texto traduce la pregunta antes de recuperar) contra las dos estrategias ya
medidas sin API (A: diccionario manual, C: control sin traducir).

La metrica es la misma que usa `scripts_medir_plan_b.py`: similitud coseno
entre la pregunta TRADUCIDA y su referencia en español, con MiniLM (el
modelo de embeddings que ya usa el proyecto y que es fiable en espanol).

Ademas mide la calidad de la traduccion en si misma, que es lo que
importa para el criterio de aceptacion del plan (§8.3 de
docs/PLAN_RAG_QUECHUA.md): media >= 0,60 y minimo >= 0,40.

Uso:
    python scripts_medir_plan_b1.py
    MINIMAX_MODELO=MiniMax-M3 python scripts_medir_plan_b1.py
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

MODELO_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
API_URL = "https://api.minimax.io/v1/chat/completions"

# La misma verdad de referencia que usa scripts_medir_plan_b.py, para que
# las dos mediciones sean comparables par a par.
REFERENCIAS = [
    ("Imayna mikhuyanqui", "Como te lavas las manos"),
    ("Haynata llaqtanchik", "Como se llama tu pueblo"),
    ("Imayna yachaqkunata qhawayki", "Cuantos hermanos tienes"),
    ("Maypi llapan llamrachiyki", "Donde fue el trabajo de tu padre"),
    ("Kaypi pachaq mikhuyani", "Yo como una manzana en el mercado"),
    ("Imayna yachayta sinqiranchik", "Cuantos años tienes"),
    ("Allinllachu simita qhaway", "Veo el camino bonito"),
    ("Huchuy uywa rikuni", "Quiero ver una vaca"),
    ("Puka wasi rikuni", "Quiero ver una casa roja"),
    ("Yachay qhawayta munani", "Quiero ver un libro"),
]

SYSTEM_PROMPT = (
    "Traduce del quechua (variante de Huancavelica, Peru) al espanol. "
    "Responde SOLO con la traduccion en espanol, sin comillas, sin "
    "explicaciones y sin repetir la frase original. Si la frase ya esta en "
    "espanol, devuelve la frase tal cual. Mantén el sentido exacto: si el "
    "original es una pregunta, la traduccion es una pregunta."
)


def leer_clave() -> str:
    """Lee la clave de MiniMax sin imprimirla."""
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

    MiniMax-M3 devuelve su razonamiento dentro del `content`, entre
    `<think>` y `</think>`, y la respuesta despues. Tomar la respuesta
    cruda da el razonamiento ("|Imayna" = como. "mikhuyanqui" - mikhuy =
    eat, -nqui"), no la traduccion. Se corta por el ultimo `</think>` y,
    si no hay, se usa la ultima linea no vacia.
    """
    texto = contenido.strip()
    if "</think>" in texto:
        texto = texto.rsplit("</think>", 1)[1].strip()
    texto = texto.strip().strip('"').strip()
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    return lineas[-1] if lineas else texto


def traducir_con_modelo(quechua: str, clave: str, modelo: str) -> str:
    """Traduce una frase con la API compatible de OpenAI de MiniMax."""
    cuerpo = {
        "model": modelo,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": quechua},
        ],
        # MiniMax gasta tokens en razonamiento antes de responder: con 256
        # se cortaba la respuesta. 2048 deja margen de sobra para una frase.
        "max_completion_tokens": 2048,
        "temperature": 0,
    }
    cabeceras = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + clave,
    }
    r = requests.post(API_URL, json=cuerpo, headers=cabeceras, timeout=(5, 90))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    return extraer_traduccion(r.json()["choices"][0]["message"]["content"])


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def main() -> int:
    clave = leer_clave()
    if not clave:
        print("No se encontro la clave de MiniMax.")
        print("Use: python -m scripts.configurar_clave minimax")
        return 1

    modelo = os.environ.get("MINIMAX_MODELO", "MiniMax-M3")
    print("=" * 74)
    print("PLAN B1: traduccion con el modelo de texto")
    print("=" * 74)
    print(f"Modelo de traduccion: {modelo}")
    print(f"Modelo de embeddings: {MODELO_EMBEDDINGS}")
    print(f"Casos: {len(REFERENCIAS)}\n")

    embeddings = TextEmbedding(model_name=MODELO_EMBEDDINGS)

    def emb(txts):
        return np.array(list(embeddings.embed(txts)))

    # Control (sin traducir) y diccionario: se miden con el mismo codigo
    # para que la comparacion sea justa.
    sys.path.insert(0, str(BASE_DIR))
    try:
        from scripts_medir_plan_b import (  # noqa: E402
            traducir_diccionario,
        )
    except ImportError:
        sys.path.insert(0, str(BASE_DIR.parent))
        from scripts_medir_plan_b import traducir_diccionario  # noqa: E402

    vectores_referencia = emb([ref for _, ref in REFERENCIAS])

    estrategias = {
        "B1_modelo": None,  # se rellena con la llamada al modelo
        "A_diccionario": traducir_diccionario,
        "C_sin_traducir": lambda q: q,
    }

    traducciones = {}
    fallos = []

    print("Traduciendo con el modelo...")
    for quechua, _ in REFERENCIAS:
        try:
            traducciones[quechua] = traducir_con_modelo(quechua, clave, modelo)
        except Exception as error:  # noqa: BLE001
            fallos.append((quechua, str(error)))
            traducciones[quechua] = quechua

    resultados = {}
    for nombre, funcion in estrategias.items():
        if funcion is None:
            traduzidas = [traducciones[q] for q, _ in REFERENCIAS]
        else:
            traduzidas = [funcion(q) for q, _ in REFERENCIAS]
        vectores = emb(traduzidas)
        sims = [cos(vectores[i], vectores_referencia[i]) for i in range(len(REFERENCIAS))]
        media = float(np.mean(sims))
        minimo = float(np.min(sims))
        resultados[nombre] = {"media": media, "min": minimo}
        print(f"\n{nombre}")
        for (q, ref), t, s in zip(REFERENCIAS, traduzidas, sims):
            print(f"   {s:.3f}  {q[:32]:34} -> {t[:52]}")
        print(f"   MEDIA={media:.3f}  MIN={minimo:.3f}")

    print("\n" + "=" * 74)
    print("VEREDICTO (criterio del plan: media >= 0.60 y minimo >= 0.40)")
    print("=" * 74)
    for nombre, valores in resultados.items():
        if nombre.startswith("C"):
            print(f"  {nombre:16} control (el problema): media {valores['media']:.3f}")
        elif valores["media"] >= 0.60 and valores["min"] >= 0.40:
            print(f"  {nombre:16} VIABLE  (media {valores['media']:.3f}, min {valores['min']:.3f})")
        elif valores["media"] >= 0.45:
            print(f"  {nombre:16} PARCIAL (media {valores['media']:.3f}, min {valores['min']:.3f})")
        else:
            print(f"  {nombre:16} NO VIABLE (media {valores['media']:.3f}, min {valores['min']:.3f})")

    if fallos:
        print(f"\nFallos de la API ({len(fallos)}):")
        for q, error in fallos:
            print(f"  {q}: {error}")

    salida = BASE_DIR / "resultado_plan_b1.json"
    salida.write_text(
        json.dumps(
            {
                "modelo_traduccion": modelo,
                "modelo_embeddings": MODELO_EMBEDDINGS,
                "resultados": resultados,
                "traducciones": traducciones,
                "fallos": fallos,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nDetalle guardado en {salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
