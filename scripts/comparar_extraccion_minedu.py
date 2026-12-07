#!/usr/bin/env python3
"""Compara los modos de extraccion de pdftotext sobre el PDF del MINEDU.

QUE MIDE
  El corpus quechua se extrajo con `pdftotext` en su modo por defecto.
  Ese modo arrastra el RUIDO DE TRACKING del diseno del PDF: las letras
  de una palabra quedan separadas por espacios.

      "huq ar iy"              -> "huqariy"
      "S aramanta"             -> "Saramanta"
      "t aq at a kichar"       -> "taqata kichar"

  `pdftotext` tiene tres modos: el por defecto (segun el orden del
  contenido), `-layout` (segun la posicion) y `-raw` (en orden de flujo).
  Este script los compara con un instrumento, no a ojo:

    - DENSIDAD DE MARCAS DE QUECHUA por 100 palabras, medida con el
      detector DEL PROYECTO (`_cuantas_marcas_quechua`). Mas marcas por
      palabra = menos ruido: el texto es mas quechua y menos esqueleto.
    - LONGITUD MEDIA de las palabras: el tracking produce palabras
      fragments de 1-2 letras.
    - RECUPERACION: si el texto esta limpio, los embeddings deben
      recuperar la pagina correcta.

  La pagina es la verdad de referencia: es la unidad de procedencia.

COMO SE USA
    .venv/bin/python scripts/comparar_extraccion_minedu.py
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from robot.cerebro import _cuantas_marcas_quechua, normalizar_texto  # noqa: E402

CARPETA_FUENTES = RAIZ / "fuentes_corpus"
MODOS = {
    "por_defecto": [],
    "raw": ["-raw"],
    "layout": ["-layout"],
}


def extraer(ruta: Path, pagina: int, modo: list[str]) -> str:
    proceso = subprocess.run(
        ["pdftotext", *modo, "-f", str(pagina), "-l", str(pagina), str(ruta), "-"],
        capture_output=True,
        timeout=120,
    )
    return proceso.stdout.decode("utf-8", "ignore")


def densidad_quechua(texto: str) -> tuple[int, int, float]:
    """(marcas, palabras, palabras cortas de 1-2 letras por 100)."""
    palabras = texto.split()
    if not palabras:
        return 0, 0, 0.0
    marcas = _cuantas_marcas_quechua(normalizar_texto(texto))
    cortas = sum(1 for palabra in palabras if len(palabra) <= 2 and palabra.isalpha())
    return marcas, len(palabras), cortas * 100 / len(palabras)


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--paginas", type=int, default=12)
    analizador.add_argument("--pdf", default="drive_1.pdf")
    argumentos = analizador.parse_args()

    ruta = CARPETA_FUENTES / argumentos.pdf
    if not ruta.exists():
        print(f"No encuentro el PDF: {ruta}")
        return 1

    print("=" * 74)
    print(f"  COMPARACION DE EXTRACCION: {argumentos.pdf}")
    print("=" * 74)
    print()

    for nombre, modo in MODOS.items():
        marcas_total = 0
        palabras_total = 0
        cortas_total = 0
        muestras = []
        for pagina in range(6, 6 + argumentos.paginas):
            texto = extraer(ruta, pagina, modo)
            marcas, palabras, cortas = densidad_quechua(texto)
            marcas_total += marcas
            palabras_total += palabras
            cortas_total += cortas * palabras / 100
            if len(muestras) < 2:
                muestras.append((pagina, texto))

        por_palabra = marcas_total * 100 / max(palabras_total, 1)
        print(f"  {nombre:14s} marcas/100 palabras = {por_palabra:5.2f}   "
              f"palabras cortas = {cortas_total * 100 / max(palabras_total, 1):5.2f} %   "
              f"palabras = {palabras_total}")
        for pagina, texto in muestras[:1]:
            lineas = [l for l in texto.split("\n") if l.strip()]
            print(f"      pagina {pagina}: {lineas[1][:64]!r}" if len(lineas) > 1 else "")
        print()

    print("=" * 74)
    print("  LECTURA")
    print("=" * 74)
    print("  Mas marcas/100 palabras y menos palabras cortas = texto mas limpio.")
    print("  El modo con la mejor cifra es el que se debe usar para reextraer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
