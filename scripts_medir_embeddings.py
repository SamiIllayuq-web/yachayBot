"""Medicion correcta del margen quechua-espanol para modelos de embeddings.

Por que la primera version daba falsos rechazos:

  E5 (y sus derivados) entrenan con prefijos ASIMETRICOS: "query: X" y
  "passage: Y" ocupan regiones distintas del espacio vectorial. Comparar un
  lado con "passage:" contra el otro con "query:" anade un offset constante
  (~0.8 en E5) que no dice nada del significado. Por eso TODAS las
  similitudes salian entre 0.79 y 0.86, correctas e incorrectas indistintas.

La medicion correcta:

  1. Prefijo SIMETRICO: las dos frases del par reciben el mismo prefijo
     ("query: " en ambos). Es el modo de evaluacion de STS.
  2. Control en espanol: pares correctos e incorrectos en el mismo idioma.
     Da la escala real del modelo y su "piso de ruido".
  3. Criterio ESCALA-INVARIANTE, no un umbral fijo:
       - ranking: min(correcto) > max(incorrecto)          [obligatorio]
       - separacion cruzada comparable a la monolingue:
         gap_cross / gap_mono >= 0.5                        [obligatorio]
       donde gap = min(correcto) - max(incorrecto)
     Un umbral fijo (0.45 / 0.30) solo vale para el modelo con el que se
     calibro; con otro modelo la escala es otra. El criterio con ratio es el
     que se puede defender en una defensa.
"""

import sys

import numpy as np
from fastembed import TextEmbedding

# --- Pares quechua <-> espanol con el MISMO significado ------------------------
QU_IGUAL = [
    ("Imayna mikhuyanqui", "Los ninos deben lavarse las manos antes de comer"),
    ("Haynata llaqtanchik", "Cual es el nombre de tu pueblo"),
    ("Imayna yachaqkunata qhawayki", "Cuantos hermanos tienes"),
    ("Maypi llapan llamrachiyki", "Donde fue el trabajo de tu padre"),
    ("Kaypi pachaq mikhuyani", "Yo como una manzana en el mercado"),
]
# --- Pares quechua <-> espanol con significado DISTINTO -----------------------
QU_DISTINTO = [
    ("Imayna mikhuyanqui", "La luna es un satelite natural de la Tierra"),
    ("Haynata llaqtanchik", "Los grados son el resultado de una division"),
    ("Imayna yachaqkunata qhawayki", "El agua se evapora con el calor del sol"),
]
# --- Control en espanol: la escala real del modelo ---------------------------
ES_IGUAL = [
    ("Los ninos deben lavarse las manos antes de comer",
     "Los ninos tienen que lavarse las manos antes de comer"),
    ("Cual es el nombre de tu pueblo", "Como se llama tu pueblo"),
    ("Cuantos hermanos tienes", "Cuantos hermanos tienes tu"),
    ("Donde fue el trabajo de tu padre", "En que lugar trabajo tu padre"),
    ("Yo como una manzana en el mercado", "Yo como una manzana en la plaza"),
]
ES_DISTINTO = [
    ("Los ninos deben lavarse las manos antes de comer",
     "La luna es un satelite natural de la Tierra"),
    ("Cual es el nombre de tu pueblo", "Los grados son el resultado de una division"),
    ("Cuantos hermanos tienes", "El agua se evapora con el calor del sol"),
]

# Prefijos: E5 los necesita; los sentence-transformers no.
PREFIJOS = {
    "intfloat/multilingual-e5-large": "query: ",
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": "",
    "minishlab/potion-multilingual-128M": "",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": "",
}

MODELOS = [
    "intfloat/multilingual-e5-large",
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
    "minishlab/potion-multilingual-128M",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
]


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def medir(nombre, prefijo, verbose=True):
    try:
        m = TextEmbedding(model_name=nombre)
    except Exception as exc:  # noqa: BLE001
        print(f"  NO SE PUDO CARGAR: {exc}")
        return None

    def emb(txt):
        return np.array(list(m.embed([prefijo + txt])))[0]

    def pares(lista):
        return [cos(emb(a), emb(b)) for a, b in lista]

    qu_igual = pares(QU_IGUAL)
    qu_dist = pares(QU_DISTINTO)
    es_igual = pares(ES_IGUAL)
    es_dist = pares(ES_DISTINTO)

    gap_cross = min(qu_igual) - max(qu_dist)
    gap_mono = min(es_igual) - max(es_dist)
    ratio = gap_cross / gap_mono if gap_mono > 0 else float("nan")

    ok_ranking = gap_cross > 0
    ok_ratio = ratio >= 0.5

    if verbose:
        print(f"\n{'=' * 72}\nMODELO: {nombre}   prefijo: {prefijo!r}\n{'=' * 72}")
        print(f"  -- quechua<->espanol, MISMO significado ({len(qu_igual)}) --")
        for (q, _), s in zip(QU_IGUAL, qu_igual):
            print(f"     {s:.3f}  {q}")
        print(f"  -- quechua<->espanol, DISTINTO significado ({len(qu_dist)}) --")
        for (q, _), s in zip(QU_DISTINTO, qu_dist):
            print(f"     {s:.3f}  {q}")
        print("  -- control ESPANOL (escala del modelo) --")
        print(f"     mismo={min(es_igual):.3f}..{max(es_igual):.3f}   "
              f"distinto={min(es_dist):.3f}..{max(es_dist):.3f}")
        print(f"\n  gap cruzado = {gap_cross:.3f}   gap mono = {gap_mono:.3f}   "
              f"ratio = {ratio:.2f}")
        print(f"  [{'OK' if ok_ranking else 'FALLA'}] ranking: min(correcto) > max(incorrecto)")
        print(f"  [{'OK' if ok_ratio else 'FALLA'}] ratio gap_cruzado/gap_mono >= 0.50")
        print(f"  VEREDICTO: {'ACEPTADO' if ok_ranking and ok_ratio else 'RECHAZADO'}")

    return {
        "modelo": nombre, "prefijo": prefijo,
        "min_qu_igual": min(qu_igual), "max_qu_dist": max(qu_dist),
        "gap_cross": gap_cross, "gap_mono": gap_mono, "ratio": ratio,
        "aceptado": ok_ranking and ok_ratio,
    }


if __name__ == "__main__":
    nombres = sys.argv[1:] or MODELOS
    resultados = []
    for nombre in nombres:
        r = medir(nombre, PREFIJOS.get(nombre, ""))
        if r:
            resultados.append(r)
    print(f"\n{'=' * 72}\nRESUMEN (criterio: ranking correcto + ratio >= 0.50)\n{'=' * 72}")
    for r in sorted(resultados, key=lambda x: -(x["ratio"] if x["ratio"] == x["ratio"] else -9)):
        print(f"  {'ACEPTADO' if r['aceptado'] else 'RECHAZADO':10} "
              f"ratio={r['ratio']:5.2f}  gap_cruzado={r['gap_cross']:6.3f}  "
              f"{r['modelo']}")
    ok = [r for r in resultados if r["aceptado"]]
    print(f"\nModelos que cumplen el criterio: {len(ok)}")
    if ok:
        print(f"  -> Adoptar: {max(ok, key=lambda x: x['ratio'])['modelo']}")
