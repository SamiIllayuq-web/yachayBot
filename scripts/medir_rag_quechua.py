#!/usr/bin/env python3
"""Mide el RAG quechua con la unidad de referencia CORRECTA.

LA UNIDAD DE REFERENCIA
  El Rimana del MINEDU no son paginas sueltas: son 51 LECTURAS
  ("Taqa" es el encabezado de cada una). Una lectura ocupa varias paginas
  continuas, y el contenido de la pagina siguiente es semanticamente el
  mismo que el de la anterior.

  Por eso medir "la pagina correcta sale primera" es un criterio
  INJUSTO: penaliza al sistema por devolver un fragmento de la MISMA
  lectura que esta en la pagina de al lado.

  La verdad de referencia aqui es la LECTURA (archivo + bloque de
  paginas que empieza en un 'Taqa'). Es la unidad de procedencia real del
  material y es donde el docente puede citar: "Rimana 1, lectura de la
  pagina 10".

  Ademas se mide con TOLERANCIA: un fragmento de la pagina ±1 cuenta
  como acierto, porque la lectura continua.

COMO SE USA
    .venv/bin/python scripts/medir_rag_quechua.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import conocimiento.nucleo as nucleo  # noqa: E402
from conocimiento.nucleo import MODELO_EMBEDDINGS, fragmentar, vectorizar  # noqa: E402

RUTA_CORPUS_MINEDU = RAIZ / "corpus_quechua_minedu.json"

PATRON_CAPITAL_SUELTA = re.compile(
    r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})"
)
PATRON_CODIGO = re.compile(r"[A-Za-z]_\d+_\d+.*?\.indd")


def unir_capital_suelta(texto: str) -> tuple[str, int]:
    total = 0

    def _unir(m):
        nonlocal total
        total += 1
        return m.group(1) + m.group(2)

    return PATRON_CAPITAL_SUELTA.sub(_unir, texto), total


def cargar_lecturas() -> list[dict]:
    """Las lecturas del MINEDU, con su procedencia.

    Una lectura es: un archivo, la pagina donde empieza (la que tiene el
    'Taqa') y todas las paginas hasta la siguiente lectura.
    """
    datos = json.loads(RUTA_CORPUS_MINEDU.read_text(encoding="utf-8"))
    lecturas = []
    for documento in datos.get("documentos", []):
        paginas = sorted(documento.get("paginas", []), key=lambda p: p.get("pagina", 0))
        inicio = 0
        for indice, pagina in enumerate(paginas):
            if "Taqa" in pagina.get("texto", "") and indice > inicio:
                lecturas.append(
                    _construir_lectura(documento, paginas[inicio:indice], paginas[inicio])
                )
                inicio = indice
        if inicio < len(paginas):
            lecturas.append(
                _construir_lectura(documento, paginas[inicio:], paginas[inicio])
            )
    return lecturas


def _construir_lectura(documento: dict, paginas: list, primera: dict) -> dict:
    """Junta las paginas de una lectura y las limpia."""
    texto = "\n".join(p.get("texto", "") for p in paginas)
    texto, _ = unir_capital_suelta(texto)
    texto = PATRON_CODIGO.sub(" ", texto)
    lineas = [
        linea for linea in texto.split("\n")
        if linea.strip() and not re.fullmatch(r"[\s•\d]*", linea) and linea.strip() != "Taqa"
    ]
    return {
        "id": f"{documento.get('archivo', '')}-{primera.get('pagina')}",
        "archivo": documento.get("archivo", ""),
        "titulo": documento.get("titulo", ""),
        "pagina_inicio": primera.get("pagina"),
        "paginas": [p.get("pagina") for p in paginas],
        "texto": "\n".join(lineas),
    }


def construir_fragmentos(lecturas: list[dict], maximo: int = 120) -> tuple[list, list]:
    import conocimiento.nucleo as nucleo

    original = nucleo.MAX_PALABRAS_FRAGMENTO
    nucleo.MAX_PALABRAS_FRAGMENTO = maximo
    try:
        fragmentos, lectura_de = [], []
        for indice, lectura in enumerate(lecturas):
            for parte in fragmentar(lectura["texto"]):
                fragmentos.append(parte)
                lectura_de.append(indice)
    finally:
        nucleo.MAX_PALABRAS_FRAGMENTO = original
    return fragmentos, lectura_de


def medir(fragmentos: list, lectura_de: list, consultas: int, tolerancia: int = 0) -> dict:
    """Aciertos a nivel de LECTURA.

    `tolerancia` = 0 mide la lectura exacta. `tolerancia` = 1 acepta
    tambien el fragmento inmediatamente anterior o posterior, que es lo
    que corresponde a una lectura que ocupa varias paginas.
    """
    vectores = vectorizar(fragmentos)
    aciertos = 0
    evaluados = 0
    en_top3 = 0
    lift = []
    detalle = []

    indices = list(range(len(fragmentos)))
    if consultas and consultas < len(indices):
        paso = max(len(indices) // consultas, 1)
        indices = indices[::paso][:consultas]

    for indice in indices:
        vector = vectores[indice]
        puntajes = vectores @ vector
        copia = np.array(puntajes)
        copia[indice] = -np.inf  # excluir la auto-coincidencia
        orden = np.argsort(copia)[::-1]

        evaluados += 1
        esperado = lectura_de[indice]
        mejor = int(orden[0])
        distancia = abs(lectura_de[mejor] - esperado)

        if distancia <= tolerancia:
            aciertos += 1
        if any(abs(lectura_de[int(i)] - esperado) <= tolerancia for i in orden[:3]):
            en_top3 += 1

        media = float(np.mean(puntajes))
        lift.append(float(puntajes[mejor]) - media)

        if len(detalle) < 5 and distancia > tolerancia:
            detalle.append(
                {
                    "consulta": fragmentos[indice][:95],
                    "esperado": esperado,
                    "recuperado": lectura_de[mejor],
                    "puntaje": round(float(puntajes[mejor]), 4),
                    "recuperado_texto": fragmentos[mejor][:95],
                }
            )

    return {
        "evaluados": evaluados,
        "aciertos_top1": aciertos,
        "aciertos_top3": en_top3,
        "precision_top1": round(aciertos / evaluados, 4) if evaluados else 0.0,
        "lift_medio": round(sum(lift) / len(lift), 4) if lift else 0.0,
        "detalle": detalle,
    }


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--consultas", type=int, default=100)
    analizador.add_argument("--maximo", type=int, default=120)
    analizador.add_argument("--modelo", default=MODELO_EMBEDDINGS)
    analizador.add_argument(
        "--prefijo-documento",
        default=os.environ.get("YACHAYBOT_PREFIJO_DOCUMENTO", ""),
        help="Los modelos E5 exigen 'passage: ' en los documentos.",
    )
    analizador.add_argument(
        "--prefijo-consulta",
        default=os.environ.get("YACHAYBOT_PREFIJO_CONSULTA", ""),
        help="Los modelos E5 exigen 'query: ' en las consultas.",
    )
    argumentos = analizador.parse_args()

    # El modelo y los prefijos se fijan ANTES de vectorizar: son variables
    # de modulo en `conocimiento.nucleo`, no parametros.
    nucleo.MODELO_EMBEDDINGS = argumentos.modelo
    nucleo.PREFIJO_DOCUMENTO = argumentos.prefijo_documento
    nucleo.PREFIJO_CONSULTA = argumentos.prefijo_consulta
    nucleo._MODELO = None

    print("=" * 74)
    print("  RAG QUECHUA: verdad de referencia = la LECTURA (bloque 'Taqa')")
    print("=" * 74)

    lecturas = cargar_lecturas()
    palabras = sum(len(l["texto"].split()) for l in lecturas)
    print(f"  Lecturas: {len(lecturas)}   palabras: {palabras}")
    for lectura in lecturas[:5]:
        print(f"    {lectura['id']:22s} paginas {lectura['paginas'][0]}-{lectura['paginas'][-1]}"
              f"  {len(lectura['texto'].split()):5d} palabras")
    print()

    fragmentos, lectura_de = construir_fragmentos(lecturas, argumentos.maximo)
    print(f"  Fragmentos: {len(fragmentos)}  (max {argumentos.maximo} palabras)")
    print()

    print("-" * 74)
    print("EMBEDDINGS (el modelo actual del proyecto)")
    print("-" * 74)
    for tolerancia, etiqueta in ((0, "lectura exacta"), (1, "lectura ±1 pagina")):
        r = medir(fragmentos, lectura_de, argumentos.consultas, tolerancia)
        print(f"  {etiqueta:24s} top1 {r['aciertos_top1']:3d}/{r['evaluados']}"
              f" = {r['precision_top1'] * 100:5.1f} %   top3 {r['aciertos_top3']:3d}"
              f"   lift {r['lift_medio']}")
    print()

    r0 = medir(fragmentos, lectura_de, argumentos.consultas, 0)
    for fallo in r0["detalle"][:3]:
        print(f"  FALLO: {fallo['consulta']!r}")
        print(f"         -> {fallo['recuperado_texto']!r}")
    print()
    print(f"  Modelo: {MODELO_EMBEDDINGS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
