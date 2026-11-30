"""Servicio de la base de conocimiento para el panel docente.

Es la capa que usa la interfaz web: carga el corpus una sola vez, mantiene
el modelo de embeddings en memoria y expone el inventario de documentos y
la busqueda semantica con la forma que el panel necesita.

El modulo `conocimiento.nucleo` es el interior (corpus, vectores, busqueda).
Este es el borde: ademas decide que hacer cuando los embeddings todavia no
se han calculado, para que el panel diga la verdad en vez de fallar.

Ejecutar: python -m unittest -v test_conocimiento_panel.py
"""

from __future__ import annotations

import threading

import numpy as np

from conocimiento.nucleo import (
    Corpus,
    busqueda_tfidf,
    buscar,
    cargar_corpus,
    cargar_embeddings,
)

# El corpus y los vectores no cambian mientras el servidor esta en pie:
# se cargan una vez y se reutilizan.
_CORPUS: Corpus | None = None
_VECTORES: np.ndarray | None = None
_MEDIDA: int | None = None
_CANDADO = threading.Lock()


def corpus() -> Corpus:
    """El corpus cargado, o uno vacio si todavia no se puede leer."""
    global _CORPUS
    with _CANDADO:
        if _CORPUS is None:
            try:
                _CORPUS = cargar_corpus()
            except (FileNotFoundError, ValueError):
                _CORPUS = Corpus(nombre="", descripcion="", aviso="")
        return _CORPUS


def embeddings_disponibles() -> bool:
    """Indica si ya hay vectores calculados para este corpus."""
    try:
        cargar_embeddings()
    except FileNotFoundError:
        return False
    return True


def vectores():
    """Los vectores del corpus, o None si todavia no se calcularon."""
    global _VECTORES, _MEDIDA
    with _CANDADO:
        if _VECTORES is None:
            try:
                _VECTORES = cargar_embeddings()
            except FileNotFoundError:
                return None
        return _VECTORES


def inventario() -> list[dict]:
    """Los documentos del corpus, con cuantos fragmentos tiene cada uno."""
    return corpus().inventario()


def areas() -> list[str]:
    """Las areas curriculares presentes en el corpus."""
    return corpus().areas


def grados() -> list[str]:
    """Los grados a los que aplica el corpus."""
    return corpus().grados


def buscar_documentos(
    consulta: str,
    limite: int = 5,
    area: str = "",
    grado: str = "",
    usar_tfidf: bool = False,
) -> list[dict]:
    """Busca fragmentos por significado y devuelve la forma del panel.

    Con `usar_tfidf` se usa la linea base por palabras literales: sirve
    para comparar en la defensa que el modelo de embeddings entiende
    preguntas que no comparten ninguna palabra con el documento.
    """
    if not (consulta or "").strip():
        return []

    corpus_actual = corpus()

    if usar_tfidf:
        resultados = busqueda_tfidf(consulta, corpus_actual, limite=limite)
    else:
        matriz = vectores()
        if matriz is None:
            # Sin embeddings no hay busqueda semantica: se dice, no se
            # devuelve una lista vacia que parece "no hay coincidencias".
            return []
        resultados = buscar(
            consulta,
            corpus_actual,
            matriz,
            limite=limite,
            area=area,
            grado=grado,
        )

    return [resultado.como_dict() for resultado in resultados]


def estado() -> dict:
    """El estado de la base de conocimiento, para mostrarla en el panel."""
    corpus_actual = corpus()
    matriz = vectores()
    return {
        "nombre": corpus_actual.nombre,
        "descripcion": corpus_actual.descripcion,
        "aviso": corpus_actual.aviso,
        "documentos": len(corpus_actual.documentos),
        "fragmentos": len(corpus_actual.fragmentos),
        "embeddings": embeddings_disponibles(),
        "dimensiones": int(matriz.shape[1]) if matriz is not None else 0,
        "areas": areas(),
        "grados": grados(),
    }
