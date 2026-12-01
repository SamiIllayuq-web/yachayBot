"""Valida el vocabulario quechua del clasificador CONTRA el corpus oficial.

Por que existe: el clasificador tematico (`robot/cerebro.py`) solo tenia
vocabulario quechua en la categoria "Lenguas y quechua". Las areas
escolares no reconocian nada en quechua, asi que el 72 % de las filas caia
en "Otros".

Regla del proyecto: las palabras quechua NO se escriben de memoria. Este
script comprueba, contra el corpus oficial del MINEDU
(`corpus_quechua_minedu.json`, quechua chanka de Huancavelica), que cada
palabra del vocabulario que hay EN EL CODIGO aparece de verdad, y con que
frecuencia. Si una palabra no aparece, se dice: o no es del corpus, o esta
mal escrita.

La fuente de verdad es `robot.cerebro.CATEGORIAS_QUECHUA`: este script no
mantiene una lista aparte, para que las dos no se desincronicen. El guard
automatico es `test_robot_quechua.py`.

Uso:
    .venv/bin/python scripts/extraer_vocabulario_quechua.py
"""

import collections
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from robot.cerebro import CATEGORIAS_QUECHUA  # noqa: E402

CORPUS = RAIZ / "corpus_quechua_minedu.json"

# Ruido del PDF: al extraer el texto entran metadatos y encabezados que NO
# son del corpus. Si uno de estos apareciera, el corpus estaria sucio.
RUIDO_ESPERADO = {
    "indd", "grado", "secundaria", "chanka", "peru", "puno", "cusco",
    "ere",
}

# Encabezados de pagina del PDF: NO son texto del corpus. `indd` aparece en
# 73 de 73 las paginas del documento 1 (es el marcado de InDesign del
# diagramador). Contarlos como vocabulario inflaria los conteos y haria que
# una palabra de encabezado pareciera frecuente.
ENCABEZADOS = {
    "indd", "grado", "secundaria", "chanka", "peru", "puno", "cusco",
    "ere", "lm", "din", "d", "p",
}


def limpiar_linea(linea: str) -> str:
    """Quita los encabezados de pagina de una linea del corpus.

    El encabezado real es "Z_01-236_4to grado Chanka SECUNDARIA.indd 4":
    el marcado del diagramador (InDesign) con el nombre del archivo. No
    se puede reconocer por el numero de palabras (son 6), asi que se
    busca el marcador ".indd", que no aparece en el texto del libro.
    """
    if not linea.strip():
        return linea
    if ".indd" in linea.lower():
        return ""
    palabras_linea = linea.lower().split()
    # Lineas cortas hechas solo de palabras de ruido.
    if len(palabras_linea) <= 4 and all(
        palabra.strip(".,;:") in ENCABEZADOS for palabra in palabras_linea
    ):
        return ""
    return linea


def texto_del_corpus() -> str:
    """Todo el texto quechua del corpus, en una sola cadena, sin encabezados."""
    datos = json.loads(CORPUS.read_text(encoding="utf-8"))
    partes = []
    for documento in datos.get("documentos", []):
        for pagina in documento.get("paginas", []):
            limpio = "\n".join(
                limpiar_linea(linea) for linea in pagina.get("texto", "").split("\n")
            )
            partes.append(limpio)
    return "\n".join(partes)


def palabras(texto: str) -> list[str]:
    """Palabras del corpus, sin tildes, en minuscula, ya REPARADAS.

    El PDF del MINEDU parte la primera letra de la palabra en un span
    aparte: "S iminchikta" en vez de "Siminchikta" (635 casos medidos). Sin
    esta reparacion, esas palabras no aparecen en el conteo y el
    vocabulario sale incompleto. El regex no toca el espanol legitimo
    ("de Educacion"), porque ahi la letra suelta va en minuscula.
    """
    texto = re.sub(
        r"(?<![A-Za-zÁÉÍÓÚÑáéíóúñ])([A-ZÁÉÍÓÚÑ]) ([a-záéíóúñ]{3,})",
        r"\1\2",
        texto,
    )
    texto = texto.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return re.findall(r"[a-z]{3,}", texto)


def principal() -> int:
    conteo = collections.Counter(palabras(texto_del_corpus()))
    print(f"Corpus: {CORPUS.name}")
    print(f"Palabras distintas: {len(conteo)}")
    print()

    problemas = 0
    for area, terminos in CATEGORIAS_QUECHUA.items():
        ok = []
        ausentes = []
        for termino in terminos:
            if " " in termino:
                n = conteo.get(termino.split()[0], 0)
                (ok if n else ausentes).append(f"{termino}(aprox {n})")
                continue
            n = conteo.get(termino, 0)
            (ok if n else ausentes).append(f"{termino}({n})")
        problemas += len(ausentes)
        print(f"=== {area} ===")
        print(f"  VALIDADAS ({len(ok)}): {', '.join(ok)}")
        print(f"  ausentes  ({len(ausentes)}): {', '.join(ausentes)}")
        print()

    print("=== RUIDO en el corpus (no deberia haber) ===")
    encontrados = {r: conteo[r] for r in RUIDO_ESPERADO if conteo.get(r)}
    print(f"  {encontrados}" if encontrados else "  ninguno")
    print()

    if problemas:
        print(f"FALLO: {problemas} palabras del codigo no estan en el corpus.")
        return 1
    print("OK: todo el vocabulario quechua del codigo esta en el corpus.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
