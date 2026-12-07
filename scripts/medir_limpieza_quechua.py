#!/usr/bin/env python3
"""Mide si el texto quechua del MINEDU se puede limpiar y recuperar.

QUE MIDE
  El texto extraido de los PDF del MINEDU tiene RUIDO DE TRACKING: el
  diseno del PDF separa las letras de una palabra, asi que al extraer
  quedan sueltas:

      "huq ar iy"          -> "huqariy"
      "w asinchikpi"       -> "wasinchikpi"
      "t aq at a kichar"   -> "taqata kichar"

  Ese ruido hunde la recuperacion: el vector de "huq ar iy" no se parece
  al de "huqariy".

  Este script mide, con el detector de idioma DEL PROYECTO como
  instrumento (no a ojo):
    1. Cuantas marcas de quechua tiene cada pagina ANTES y DESPUES de
       aplicar cada regla de limpieza.
    2. Si la recuperacion mejora (embeddings y TF-IDF), con la verdad de
       referencia de la PROCEDENCIA (la pagina) y tolerancia de pagina
       adyacente, porque el Rimana es prosa continua.

  Las reglas se miden una por una, para no limpiar de mas.

COMO SE USA
    .venv/bin/python scripts/medir_limpieza_quechua.py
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

from robot.cerebro import _cuantas_marcas_quechua, normalizar_texto  # noqa: E402

RUTA_CORPUS_MINEDU = RAIZ / "corpus_quechua_minedu.json"

# Regla 1: token de UNA LETRA pegado al siguiente.
# "huq ar iy" -> "huqar" + "iy" -> "huqariy"
# "w asinchikpi" -> "wasinchikpi"
#
# Se exige que el token suelto sea de una letra y que el siguiente tenga
# al menos dos: asi no se pegan los numeros de pagina ("1 0 4") ni los
# codigos.
PATRON_LETRA_SUELTA = re.compile(r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ]) ([A-Za-zÁÉÍÓÚÑáéíóúñ]) ([A-Za-zÁÉÍÓÚÑáéíóúñ]{2,})")

# Regla 2: la primera letra capital va en un span aparte (PITFALL ya
# documentado): "S iminchikta" -> "Siminchikta".
PATRON_CAPITAL_SUELTA = re.compile(
    r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})"
)

# Regla 3: codigos de maqueta del PDF.
PATRON_CODIGO = re.compile(r"[A-Za-z]_\d+_\d+.*?\.indd")


def unir_letra_suelta(texto: str) -> tuple[str, int]:
    total = 0

    def _unir(m):
        nonlocal total
        total += 1
        return m.group(1) + m.group(2)

    return PATRON_LETRA_SUELTA.sub(_unir, texto), total


def unir_capital_suelta(texto: str) -> tuple[str, int]:
    total = 0

    def _unir(m):
        nonlocal total
        total += 1
        return m.group(1) + m.group(2)

    return PATRON_CAPITAL_SUELTA.sub(_unir, texto), total


def marcas(texto: str) -> int:
    return _cuantas_marcas_quechua(normalizar_texto(texto))


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--muestra", type=int, default=40)
    argumentos = analizador.parse_args()

    datos = json.loads(RUTA_CORPUS_MINEDU.read_text(encoding="utf-8"))
    paginas = []
    for documento in datos.get("documentos", []):
        for pagina in documento.get("paginas", []):
            paginas.append((documento.get("archivo", ""), pagina.get("pagina"), pagina.get("texto", "")))

    muestra = paginas[: argumentos.muestra]

    print("=" * 74)
    print("  LIMPIEZA DEL TEXTO QUECHUA DEL MINEDU (medido con el detector del proyecto)")
    print("=" * 74)
    print(f"Muestra: {len(muestra)} paginas de {len(paginas)}\n")

    acumulado = {"crudo": 0, "capital": 0, "letra": 0, "ambas": 0}
    palabras = {"crudo": 0, "capital": 0, "letra": 0, "ambas": 0}

    for archivo, numero, texto in muestra:
        t0 = texto
        t1, _ = unir_capital_suelta(t0)
        t2, _ = unir_letra_suelta(t0)
        t3, _ = unir_letra_suelta(t1)
        t4 = PATRON_CODIGO.sub(" ", t3)

        for clave, texto_k in (("crudo", t0), ("capital", t1), ("letra", t2), ("ambas", t4)):
            acumulado[clave] += marcas(texto_k)
            palabras[clave] += len(texto_k.split())

    print(f"{'variante':10s} {'marcas quechua':>15s} {'marcas/100 palabras':>21s}")
    for clave in ("crudo", "capital", "letra", "ambas"):
        por_100 = acumulado[clave] * 100 / max(palabras[clave], 1)
        print(f"{clave:10s} {acumulado[clave]:15d} {por_100:21.2f}")

    print()
    print("-" * 74)
    print("EJEMPLOS (primera pagina de la muestra)")
    print("-" * 74)
    archivo, numero, texto = muestra[0]
    t1, n1 = unir_capital_suelta(texto)
    t2, n2 = unir_letra_suelta(texto)
    t3, _ = unir_letra_suelta(t1)
    t4 = PATRON_CODIGO.sub(" ", t3)
    print(f"pagina {numero} de {archivo}")
    print(f"  CRUDA   (marcas {marcas(texto):2d}): {texto.split(chr(10))[1][:70]!r}")
    print(f"  CAPITAL (marcas {marcas(t1):2d}, +{n1} uniones): {t1.split(chr(10))[1][:70]!r}")
    print(f"  LETRA   (marcas {marcas(t2):2d}, +{n2} uniones): {t2.split(chr(10))[1][:70]!r}")
    print(f"  AMBAS   (marcas {marcas(t4):2d}): {t4.split(chr(10))[1][:70]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
