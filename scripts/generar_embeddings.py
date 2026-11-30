"""Calcula los embeddings del corpus y los guarda.

La primera ejecucion descarga el modelo multilingue (ONNX, sin torch) a la
cache de HuggingFace. Las siguientes reutilizan el vector guardado.

Uso:
    python -m scripts.generar_embeddings
    python -m scripts.generar_embeddings --forzar
"""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from conocimiento.nucleo import (  # noqa: E402
    MODELO_EMBEDDINGS,
    RUTA_METADATOS,
    RUTA_VECTORES,
    cargar_corpus,
    generar_embeddings,
)


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument(
        "--forzar",
        action="store_true",
        help="Recalcula los embeddings aunque ya exista el archivo.",
    )
    argumentos = analizador.parse_args()

    corpus = cargar_corpus()
    print("=" * 64)
    print("  GENERACION DE EMBEDDINGS - YACHAYBOT")
    print("=" * 64)
    print(f"Corpus    : {corpus.nombre}")
    print(f"Documentos: {len(corpus.documentos)}")
    print(f"Fragmentos: {len(corpus.fragmentos)}")
    print(f"Modelo    : {MODELO_EMBEDDINGS}")
    print()

    resultado = generar_embeddings(corpus, forzar=argumentos.forzar)

    if resultado["estado"] == "reutilizado":
        print("[OK] Los embeddings ya existian. Usa --forzar para recalcular.")
        return 0

    print(f"[OK] {resultado['fragmentos']} embeddings calculados.")
    print(f"     Dimensiones: {resultado['dimensiones']}")
    print(f"     Guardados en: {RUTA_VECTORES}")
    print(f"     Metadatos en: {RUTA_METADATOS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
