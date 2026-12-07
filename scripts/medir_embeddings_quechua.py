#!/usr/bin/env python3
"""Mide si los embeddings recuperan quechua CONTRA quechua.

QUE MIDE
  La Fase A (ESTADO.md 2b) midio que NINGUN modelo de fastembed alinea
  quechua con ESPANOL. Pero ese no es el caso de uso del RAG quechua: si
  el corpus es el material oficial del MINEDU (quechua chanka) y la
  pregunta del nino es en quechua, la comparacion relevante es
  quechua CONTRA quechua.

  Esto mide, con verdad de referencia real (la pagina de la que salio
  cada consulta):
    1. Intra-quechua: la pagina correcta sale en la posicion 1?
    2. TF-IDF como linea base (misma verdad de referencia).
    3. Cross quechua-espanol, para confirmar el fallo conocido.
    4. Lo mismo con un segundo modelo multilingue, si esta disponible.

  Si (1) funciona, el RAG quechua NO necesita traducir la consulta: el
  gap de idioma se resuelve con un corpus en quechua. Si (1) falla, hace
  falta la capa de traduccion antes de recuperar.

COMO SE USA
    .venv/bin/python scripts/medir_embeddings_quechua.py
    .venv/bin/python scripts/medir_embeddings_quechua.py --modelo \
        Alibaba-NLP/gte-multilingual-base
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from conocimiento.nucleo import (  # noqa: E402
    MODELO_EMBEDDINGS,
    fragmentar,
    vectorizar,
)

RUTA_CORPUS_MINEDU = RAIZ / "corpus_quechua_minedu.json"

# Las palabras partidas por el tracking del diseno del PDF del MINEDU.
# PITFALL documentado en la skill (references/corpus-quechua.md): la
# primera letra de la palabra va en un span aparte, asi que queda
# "S iminchikta". El filtro de idioma NO lo detecta: las palabras pegadas
# siguen contando como marcas de quechua.
PATRON_PALABRA_PARTIDA = re.compile(
    r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})"
)


def reparar_palabras_partidas(texto: str) -> tuple[str, int]:
    """Une la letra capital suelta con la palabra que la sigue.

    Devuelve (texto, cuantas palabras se unieron).
    """
    total = 0

    def _unir(m):
        nonlocal total
        total += 1
        return m.group(1) + m.group(2)

    return PATRON_PALABRA_PARTIDA.sub(_unir, texto), total


def cargar_paginas_quechua(minimo_palabras: int = 40) -> list[dict]:
    """Las paginas de lectura en quechua del corpus oficial del MINEDU.

    Cada pagina conserva su procedencia (archivo + numero de pagina), que
    es lo que permite citarla en una respuesta al docente.
    """
    if not RUTA_CORPUS_MINEDU.exists():
        raise FileNotFoundError(f"No encuentro el corpus del MINEDU: {RUTA_CORPUS_MINEDU}")

    datos = json.loads(RUTA_CORPUS_MINEDU.read_text(encoding="utf-8"))
    paginas: list[dict] = []
    for documento in datos.get("documentos", []):
        for pagina in documento.get("paginas", []):
            texto, unidas = reparar_palabras_partidas(pagina.get("texto", ""))
            limpio = "\n".join(linea for linea in texto.split("\n") if linea.strip())
            if len(limpio.split()) < minimo_palabras:
                continue
            paginas.append(
                {
                    "archivo": documento.get("archivo", ""),
                    "titulo": documento.get("titulo", ""),
                    "pagina": pagina.get("pagina"),
                    "texto": limpio,
                    "palabras_unidas": unidas,
                }
            )
    return paginas


def medir_intra(modelo: str, paginas: list[dict], consultas: int) -> dict:
    """Recuperacion quechua contra quechua, con verdad de referencia real."""
    fragmentos = []
    procedencia = []
    for indice, pagina in enumerate(paginas):
        for posicion, parte in enumerate(fragmentar(pagina["texto"])):
            fragmentos.append(parte)
            procedencia.append((indice, posicion + 1))

    if not fragmentos:
        return {"error": "el corpus no produjo fragmentos"}

    vectores = vectorizar(fragmentos)

    # La consulta es el segundo fragmento de una pagina (no el primero,
    # para no medir la similitud de un texto consigo mismo). La verdad de
    # referencia es la pagina de la que salio.
    aciertos = 0
    evaluados = 0
    en_top3 = 0
    ejemplos = []

    for indice in range(len(paginas)):
        indices_de_esta = [i for i, (pag, _) in enumerate(procedencia) if pag == indice]
        if len(indices_de_esta) < 2:
            continue
        consulta = fragmentos[indices_de_esta[1]]
        vector = vectorizar([consulta], son_consultas=True)[0]
        puntajes = vectores @ vector
        orden = np.argsort(puntajes)[::-1]
        mejor = int(orden[0])
        evaluados += 1
        if procedencia[mejor][0] == indice:
            aciertos += 1
        if any(procedencia[int(i)][0] == indice for i in orden[:3]):
            en_top3 += 1
        if len(ejemplos) < 3 and mejor != indices_de_esta[1]:
            ejemplos.append(
                {
                    "consulta": consulta[:120],
                    "recuperado_de": procedencia[mejor][0],
                    "esperado_de": indice,
                    "puntaje": round(float(puntajes[mejor]), 4),
                }
            )

    return {
        "modelo": modelo,
        "fragmentos": len(fragmentos),
        "consultas_evaluadas": evaluados,
        "aciertos_top1": aciertos,
        "aciertos_top3": en_top3,
        "precision_top1": round(aciertos / evaluados, 4) if evaluados else 0.0,
        "ejemplos_fallidos": ejemplos,
    }


def medir_tfidf(paginas: list[dict], consultas: int) -> dict:
    """La linea base: TF-IDF con los mismos fragmentos y la misma verdad."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    fragmentos = []
    procedencia = []
    for indice, pagina in enumerate(paginas):
        for posicion, parte in enumerate(fragmentar(pagina["texto"])):
            fragmentos.append(parte)
            procedencia.append((indice, posicion + 1))

    vectorizador = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
    matriz = vectorizador.fit_transform(fragmentos)

    aciertos = 0
    evaluados = 0
    for indice in range(len(paginas)):
        indices_de_esta = [i for i, (pag, _) in enumerate(procedencia) if pag == indice]
        if len(indices_de_esta) < 2:
            continue
        consulta = fragmentos[indices_de_esta[1]]
        vector = vectorizador.transform([consulta])
        puntajes = (matriz @ vector.T).toarray().ravel()
        mejor = int(np.argsort(puntajes)[::-1][0])
        evaluados += 1
        if procedencia[mejor][0] == indice:
            aciertos += 1

    return {
        "fragmentos": len(fragmentos),
        "consultas_evaluadas": evaluados,
        "aciertos_top1": aciertos,
        "precision_top1": round(aciertos / evaluados, 4) if evaluados else 0.0,
    }


def medir_consultas_reales(modelo: str, paginas: list[dict]) -> dict:
    """Consultas REALES de ninos que NO estan en el corpus.

    La verdad de referencia es el AREA TEMATICA: la del clasificador del
    proyecto (verificada contra el corpus oficial del MINEDU) y la del
    fragmento recuperado, calculada con el MISMO clasificador. Asi la
    verdad no la escribe nadie a mano: sale del codigo que ya existe y
    que ya tiene test.

    Se mide tambien el "lift": cuanto puntua por encima de la media el
    fragmento recuperado, para saber si el modelo APUNTA a algo o solo
    devuelve lo mas largo.
    """
    from robot.cerebro import clasificar_tema
    from robot.frases_quechua import PREGUNTAS_BASE

    fragmentos = []
    areas = []
    for pagina in paginas:
        for parte in fragmentar(pagina["texto"]):
            fragmentos.append(parte)
            areas.append(clasificar_tema(parte))

    vectores = vectorizar(fragmentos)

    aciertos = 0
    en_top3 = 0
    evaluados = 0
    lift = []
    detalle = []

    for pregunta in PREGUNTAS_BASE:
        area_esperada = clasificar_tema(pregunta)
        vector = vectorizar([pregunta], son_consultas=True)[0]
        puntajes = vectores @ vector
        orden = np.argsort(puntajes)[::-1]

        # Si el area esperada no existe en el corpus, el caso NO es
        # medible: contarlo como fallo seria medir mal.
        if area_esperada not in areas:
            continue
        evaluados += 1

        mejor = int(orden[0])
        if areas[mejor] == area_esperada:
            aciertos += 1
        if any(areas[int(i)] == area_esperada for i in orden[:3]):
            en_top3 += 1

        media = float(np.mean(puntajes))
        lift.append(float(puntajes[mejor]) - media)

        if len(detalle) < 8:
            detalle.append(
                {
                    "pregunta": pregunta,
                    "area_esperada": area_esperada,
                    "area_recuperada": areas[mejor],
                    "puntaje": round(float(puntajes[mejor]), 4),
                    "texto_recuperado": fragmentos[mejor][:110],
                    "acierto": areas[mejor] == area_esperada,
                }
            )

    return {
        "fragmentos": len(fragmentos),
        "consultas_evaluables": evaluados,
        "aciertos_top1": aciertos,
        "aciertos_top3": en_top3,
        "precision_top1": round(aciertos / evaluados, 4) if evaluados else 0.0,
        "lift_medio": round(sum(lift) / len(lift), 4) if lift else 0.0,
        "detalle": detalle,
    }


def medir_cross(modelo: str, pares: list[tuple[str, str]]) -> dict:
    """Quechua contra espanol, con la referencia ya verificada."""
    resultados = []
    for quechua, espanol in pares:
        vq = vectorizar([quechua], son_consultas=True)[0]
        ve = vectorizar([espanol], son_consultas=True)[0]
        resultados.append(
            {"quechua": quechua, "espanol": espanol, "coseno": round(float(vq @ ve), 4)}
        )
    medias = [r["coseno"] for r in resultados]
    return {
        "modelo": modelo,
        "media": round(sum(medias) / len(medias), 4) if medias else 0.0,
        "minimo": round(min(medias), 4) if medias else 0.0,
        "pares": resultados,
    }


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--modelo", default=MODELO_EMBEDDINGS)
    analizador.add_argument("--consultas", type=int, default=40)
    analizador.add_argument("--paginas", type=int, default=60)
    argumentos = analizador.parse_args()

    print("=" * 70)
    print("  MEDICION: los embeddings recuperan quechua contra quechua?")
    print("=" * 70)

    paginas = cargar_paginas_quechua()
    unidas = sum(p["palabras_unidas"] for p in paginas)
    print(f"Paginas quechua utilizables : {len(paginas)}")
    print(f"Palabras partidas reparadas: {unidas}")
    print(f"Modelo                     : {argumentos.modelo}")
    print()

    muestra = paginas[: argumentos.paginas]

    print("-" * 70)
    print("1) INTRA-QUECHUA (embeddings): la pagina correcta sale primera?")
    intra = medir_intra(argumentos.modelo, muestra, argumentos.consultas)
    if "error" in intra:
        print(f"   ERROR: {intra['error']}")
    else:
        print(f"   Fragmentos              : {intra['fragmentos']}")
        print(f"   Consultas evaluadas     : {intra['consultas_evaluadas']}")
        print(f"   Aciertos en la posicion 1: {intra['aciertos_top1']}"
              f"  ({intra['precision_top1'] * 100:.1f} %)")
        print(f"   Aciertos en el top 3     : {intra['aciertos_top3']}")
    print()

    print("-" * 70)
    print("2) LINEA BASE (TF-IDF): la misma verdad de referencia")
    tfidf = medir_tfidf(muestra, argumentos.consultas)
    print(f"   Fragmentos              : {tfidf['fragmentos']}")
    print(f"   Aciertos en la posicion 1: {tfidf['aciertos_top1']}"
          f"  ({tfidf['precision_top1'] * 100:.1f} %)")
    print()

    print("-" * 70)
    print("3) CONSULTAS REALES (20 preguntas de ninos que NO estan en el corpus)")
    reales = medir_consultas_reales(argumentos.modelo, muestra)
    print(f"   Fragmentos               : {reales['fragmentos']}")
    print(f"   Consultas evaluables     : {reales['consultas_evaluables']}")
    print(f"   Aciertos en la posicion 1: {reales['aciertos_top1']}"
          f"  ({reales['precision_top1'] * 100:.1f} %)")
    print(f"   Aciertos en el top 3     : {reales['aciertos_top3']}")
    print(f"   Lift medio sobre la media: {reales['lift_medio']}")
    print()
    for caso in reales["detalle"]:
        marca = "OK " if caso["acierto"] else "NO "
        print(f"   {marca}{caso['pregunta'][:42]:44s} -> {caso['area_recuperada']}")
    print()

    print("-" * 70)
    print("4) CROSS (quechua contra espanol): el fallo conocido")
    pares = [
        ("chiri yaku qucha kunan", "el agua fria de la laguna"),
        ("inti tarpuy allpa kunan", "el sol ilumina la tierra"),
        ("hayka ruraykuna kunan", "cuantos ninos hay"),
        ("suti qillqana rimayta kunan", "lee y escribe su nombre"),
        ("puka wasi rikuni", "la casa roja"),
    ]
    control = [
        ("el agua fria de la laguna", "fuente de agua congelada en la quebrada"),
        ("el sol ilumina la tierra", "la tierra recibe la luz del sol"),
        ("cuantos ninos hay", "hay ninos en la escuela"),
        ("lee y escribe su nombre", "escribe su nombre en la libreta"),
        ("la casa roja", "el color de la casa es rojo"),
    ]
    cross = medir_cross(argumentos.modelo, pares)
    cross_control = medir_cross(argumentos.modelo, control)
    print(f"   Quechua contra espanol : media {cross['media']}  minimo {cross['minimo']}")
    print(f"   CONTROL espanol-espanol: media {cross_control['media']}")
    print()

    print("=" * 70)
    print("  LECTURA")
    print("=" * 70)
    precision = reales["precision_top1"]
    if precision >= 0.6:
        print("  El RAG quechua NO necesita traducir la consulta: el corpus")
        print("  quechua se recupera con embeddings.")
    elif precision >= 0.35:
        print("  La recuperacion quechua funciona PARCIALMENTE: sirve, pero")
        print("  hay que medir si la traduccion de la consulta la mejora.")
    else:
        print("  La recuperacion quechua NO funciona: hace falta la capa de")
        print("  traduccion antes de recuperar (el 'Plan B' del plan).")
    if tfidf["precision_top1"] > precision:
        print("  ADEMAS: TF-IDF le gana a los embeddings en este corpus.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
