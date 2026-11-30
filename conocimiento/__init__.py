"""Base de conocimiento de YACHAYBOT (Unidad III).

Este paquete implementa la recuperacion de conocimiento propio del dominio:
documentos del corpus, sus fragmentos, la representacion vectorial y la
busqueda semantica que usa el agente docente.

Modulos:
- `nucleo`: corpus, fragmentacion, embeddings, busqueda y linea base TF-IDF.
"""

from conocimiento.nucleo import (
    Corpus,
    Fragmento,
    Resultado,
    MODELO_EMBEDDINGS,
    busqueda_tfidf,
    buscar,
    cargar_corpus,
    cargar_embeddings,
    fragmentar,
    generar_embeddings,
    similitud_coseno,
    vectorizar,
)

__all__ = [
    "Corpus",
    "Fragmento",
    "Resultado",
    "MODELO_EMBEDDINGS",
    "busqueda_tfidf",
    "buscar",
    "cargar_corpus",
    "cargar_embeddings",
    "fragmentar",
    "generar_embeddings",
    "similitud_coseno",
    "vectorizar",
]
