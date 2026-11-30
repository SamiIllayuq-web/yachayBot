"""Base de conocimiento de YACHAYBOT: documentos, embeddings y busqueda.

Este modulo es el interior de la Unidad III. Antes el agente docente solo
contaba registros del historial; ahora ademas puede recuperar contenido
propio del dominio y responder a partir de el.

El diseño tiene tres piezas:

1. **Corpus** (`datos/corpus_prueba.json`): documentos con area, grado y
   tema. Cada documento se fragmenta en unidades autonomas.
2. **Embeddings**: cada fragmento se representa como un vector. Se usa
   `fastembed` (ONNX, sin torch) con un modelo multilingue. Los vectores
   se guardan en un `.npy` para no depender de `pgvector`, que no esta
   disponible en esta maquina.
3. **Busqueda**: la consulta se vectoriza y se compara con todos los
   fragmentos por similitud coseno. Con un corpus de este tamano la
   busqueda exhaustiva es mas rapida que un indice aproximado, y es
   defendible en la defensa.

La linea base de la Semana 10 es TF-IDF (`scikit-learn`), que se calcula
en el mismo modulo para poder comparar rankings.

Nota sobre el hardware: el modelo de embeddings se descarga la primera vez
y se guarda en la cache de HuggingFace.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
CARPETA_DATOS = BASE_DIR / "conocimiento" / "datos"
RUTA_CORPUS = CARPETA_DATOS / "corpus_prueba.json"
RUTA_VECTORES = CARPETA_DATOS / "embeddings.npy"
RUTA_METADATOS = CARPETA_DATOS / "embeddings_meta.json"

# Modelo multilingue pequeno: funciona con espanol y quechua.
# `paraphrase-multilingual-MiniLM-L12-v2` cubre ~50 idiomas, pesa 0.22 GB
# (ONNX, sin torch) y NO exige prefijos distintos para consulta y
# documento, a diferencia de la familia E5.
MODELO_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Prefijos que exigen algunos modelos E5. Este no los necesita, pero se
# dejan configurables por si se cambia de modelo.
PREFIJO_DOCUMENTO = os.environ.get("YACHAYBOT_PREFIJO_DOCUMENTO", "")
PREFIJO_CONSULTA = os.environ.get("YACHAYBOT_PREFIJO_CONSULTA", "")

# Cache del modelo: se descarga una vez y se reutiliza.
_MODELO = None


# ----------------------------- Fragmentos -----------------------------

# Un fragmento debe entenderse por si solo: se recuperara y se mostrara al
# docente sin el resto del documento. Por eso tiene un minimo y un maximo.
MIN_PALABRAS_FRAGMENTO = 15
MAX_PALABRAS_FRAGMENTO = 120


@dataclass
class Fragmento:
    """Un fragmento recuperable del corpus."""

    id: str
    documento_id: str
    titulo: str
    area: str
    grado: str
    tema: str
    fuente: str
    texto: str
    # La posicion es 1-based para que coincida con el id del fragmento
    # ("DOC-MAT-002.3") y con la forma en que se cita: [DOC-MAT-002.3].
    posicion: int = 1

    @property
    def referencia(self) -> str:
        """Como se cita el fragmento en una respuesta al docente."""
        return f"[{self.documento_id}.{self.posicion}]"

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "documento_id": self.documento_id,
            "titulo": self.titulo,
            "area": self.area,
            "grado": self.grado,
            "tema": self.tema,
            "fuente": self.fuente,
            "texto": self.texto,
            "posicion": self.posicion,
            "referencia": self.referencia,
        }


@dataclass
class Corpus:
    """Los documentos del corpus y sus fragmentos."""

    nombre: str = ""
    descripcion: str = ""
    aviso: str = ""
    documentos: list = field(default_factory=list)
    fragmentos: list = field(default_factory=list)

    @property
    def areas(self) -> list[str]:
        return sorted({d.get("area", "") for d in self.documentos if d.get("area")})

    @property
    def grados(self) -> list[str]:
        return sorted({d.get("grado", "") for d in self.documentos if d.get("grado")})

    def inventario(self) -> list[dict]:
        """El inventario de documentos que pide el Hito III."""
        por_fragmento: dict[str, int] = {}
        for fragmento in self.fragmentos:
            por_fragmento[fragmento.documento_id] = (
                por_fragmento.get(fragmento.documento_id, 0) + 1
            )
        return [
            {
                "id": documento.get("id"),
                "titulo": documento.get("titulo"),
                "area": documento.get("area"),
                "grado": documento.get("grado"),
                "tema": documento.get("tema"),
                "fuente": documento.get("fuente"),
                "fragmentos": por_fragmento.get(documento.get("id", ""), 0),
                "palabras": len(documento.get("contenido", "").split()),
            }
            for documento in self.documentos
        ]


def fragmentar(texto: str) -> list[str]:
    """Corta un documento en fragmentos autonomos.

    Se parte por oraciones y se agrupan en bloques de 15 a 120 palabras:
    un fragmento debe entenderse por si solo, porque se recuperara y se
    mostrara al docente sin el resto del documento.
    """
    texto = (texto or "").strip()
    if not texto:
        return []

    # Se separa en oraciones, respetando los signos de puntuacion.
    oraciones = re.split(r"(?<=[.!?])\s+", texto.replace("\n", " "))
    oraciones = [o.strip() for o in oraciones if o.strip()]

    fragmentos: list[str] = []
    actual: list[str] = []
    palabras_actual = 0

    for oracion in oraciones:
        palabras = len(oracion.split())
        # Una sola oracion mas larga que el maximo se parte por palabras:
        # si no, el fragmento seria demasiado grande para la ventana del
        # modelo y no serviria para recuperar.
        if palabras > MAX_PALABRAS_FRAGMENTO:
            if actual:
                fragmentos.append(" ".join(actual))
                actual, palabras_actual = [], 0
            partes = oracion.split()
            for inicio in range(0, len(partes), MAX_PALABRAS_FRAGMENTO):
                fragmentos.append(" ".join(partes[inicio:inicio + MAX_PALABRAS_FRAGMENTO]))
            continue

        if palabras_actual and palabras_actual + palabras > MAX_PALABRAS_FRAGMENTO:
            fragmentos.append(" ".join(actual))
            actual, palabras_actual = [], 0
        actual.append(oracion)
        palabras_actual += palabras

    if actual:
        fragmentos.append(" ".join(actual))

    # Un fragmento con menos de 15 palabras no sirve para recuperar.
    return [f.strip() for f in fragmentos if len(f.split()) >= MIN_PALABRAS_FRAGMENTO]


def cargar_corpus(ruta: Path | None = None) -> Corpus:
    """Carga el corpus y lo fragmenta."""
    ruta = ruta or RUTA_CORPUS
    if not ruta.exists():
        raise FileNotFoundError(f"No encuentro el corpus: {ruta}")

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    meta = datos.get("meta", {})
    corpus = Corpus(
        nombre=meta.get("nombre", ""),
        descripcion=meta.get("descripcion", ""),
        aviso=meta.get("aviso", ""),
        documentos=list(datos.get("documentos", [])),
    )

    for documento in corpus.documentos:
        partes = fragmentar(documento.get("contenido", ""))
        for indice, parte in enumerate(partes):
            # La posicion es 1-based: el id del fragmento ("DOC-X.1") y la
            # cita coinciden, y no hay un "fragmento 0" que confunda al docente.
            posicion = indice + 1
            corpus.fragmentos.append(
                Fragmento(
                    id=f"{documento.get('id')}.{posicion}",
                    documento_id=documento.get("id", ""),
                    titulo=documento.get("titulo", ""),
                    area=documento.get("area", ""),
                    grado=documento.get("grado", ""),
                    tema=documento.get("tema", ""),
                    fuente=documento.get("fuente", ""),
                    texto=parte,
                    posicion=posicion,
                )
            )

    return corpus


# ----------------------------- Embeddings -----------------------------


def _modelo():
    """Carga el modelo de embeddings (se descarga la primera vez)."""
    global _MODELO
    if _MODELO is None:
        from fastembed import TextEmbedding

        _MODELO = TextEmbedding(model_name=MODELO_EMBEDDINGS)
    return _MODELO


def vectorizar(textos: list[str], son_consultas: bool = False) -> np.ndarray:
    """Convierte textos en vectores normalizados.

    Los modelos E5 necesitan un prefijo distinto para consultas y para
    documentos: sin el, los espacios no son comparables.
    """
    if not textos:
        return np.zeros((0, 0), dtype=np.float32)

    prefijo = PREFIJO_CONSULTA if son_consultas else PREFIJO_DOCUMENTO
    preparados = [f"{prefijo}{texto.strip()}" for texto in textos]
    vectores = np.array(list(_modelo().embed(preparados)), dtype=np.float32)

    # Normalizacion: la similitud coseno queda como un producto escalar.
    normas = np.linalg.norm(vectores, axis=1, keepdims=True)
    normas[normas == 0] = 1.0
    return vectores / normas


def generar_embeddings(corpus: Corpus, forzar: bool = False) -> dict:
    """Calcula y guarda los embeddings de todos los fragmentos."""
    if not corpus.fragmentos:
        raise ValueError("El corpus no tiene fragmentos.")

    if RUTA_VECTORES.exists() and not forzar:
        return {"estado": "reutilizado", "fragmentos": len(corpus.fragmentos)}

    vectores = vectorizar([f.texto for f in corpus.fragmentos])
    np.save(RUTA_VECTORES, vectores)

    RUTA_METADATOS.write_text(
        json.dumps(
            {
                "modelo": MODELO_EMBEDDINGS,
                "fragmentos": len(corpus.fragmentos),
                "dimensiones": int(vectores.shape[1]),
                "ids": [f.id for f in corpus.fragmentos],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return {
        "estado": "generados",
        "fragmentos": len(corpus.fragmentos),
        "dimensiones": int(vectores.shape[1]),
    }


def cargar_embeddings() -> np.ndarray:
    """Carga los vectores guardados."""
    if not RUTA_VECTORES.exists():
        raise FileNotFoundError(
            f"No hay embeddings calculados: {RUTA_VECTORES}. "
            "Ejecuta `python -m scripts.generar_embeddings`."
        )
    return np.load(RUTA_VECTORES)


# ----------------------------- Busqueda -----------------------------


@dataclass
class Resultado:
    """Un fragmento recuperado, con su puntaje de similitud."""

    fragmento: Fragmento
    puntaje: float
    posicion: int = 0

    def como_dict(self) -> dict:
        datos = self.fragmento.como_dict()
        datos.update(
            {"puntaje": round(self.puntaje, 4), "posicion": self.posicion}
        )
        return datos


def similitud_coseno(consulta: np.ndarray, matriz: np.ndarray) -> np.ndarray:
    """Similitud coseno de un vector contra una matriz de vectores."""
    if matriz.size == 0:
        return np.zeros(0, dtype=np.float32)
    return matriz @ consulta


def buscar(
    consulta: str,
    corpus: Corpus,
    vectores: np.ndarray | None = None,
    limite: int = 5,
    area: str = "",
    grado: str = "",
    vector_consulta: np.ndarray | None = None,
) -> list[Resultado]:
    """Busca los fragmentos mas similares a la consulta.

    La busqueda es exhaustiva: con un corpus de cientos de fragmentos,
    comparar todos contra todos es mas rapido que montar un indice
    aproximado, y no depende de `pgvector`.

    Se puede pasar `vector_consulta` ya calculado para no cargar el modelo
    de embeddings en cada llamada (lo usan las pruebas y el panel).
    """
    if vectores is None:
        vectores = cargar_embeddings()

    if vector_consulta is None:
        vector_consulta = vectorizar([consulta], son_consultas=True)[0]
    else:
        vector_consulta = np.asarray(vector_consulta, dtype=np.float32)
    puntajes = similitud_coseno(vector_consulta, vectores)

    candidatos = []
    for indice, fragmento in enumerate(corpus.fragmentos):
        if area and fragmento.area != area:
            continue
        if grado and fragmento.grado != grado:
            continue
        candidatos.append((indice, float(puntajes[indice])))

    # Se ordenan por puntaje y se toma el mejor de cada documento, para que
    # la respuesta no venga con cinco trozos del mismo texto.
    candidatos.sort(key=lambda par: par[1], reverse=True)

    vistos: set[str] = set()
    resultados: list[Resultado] = []
    for indice, puntaje in candidatos:
        fragmento = corpus.fragmentos[indice]
        if fragmento.documento_id in vistos:
            continue
        vistos.add(fragmento.documento_id)
        resultados.append(
            Resultado(fragmento=fragmento, puntaje=puntaje, posicion=len(resultados))
        )
        if len(resultados) >= limite:
            break

    return resultados


# ----------------------------- Linea base TF-IDF -----------------------------


def busqueda_tfidf(
    consulta: str, corpus: Corpus, limite: int = 5
) -> list[Resultado]:
    """Busqueda por TF-IDF: la linea base de la Semana 10.

    Sirve para comparar con los embeddings neuronales. TF-IDF solo
    comparten palabras literales: "precio" y "costo" no coinciden, aunque
    signifiquen lo mismo. Esa diferencia es justamente lo que mejora el
    modelo de embeddings.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer

    if not corpus.fragmentos:
        return []

    vectorizador = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), lowercase=True
    )
    textos = [f.texto for f in corpus.fragmentos]
    matriz = vectorizador.fit_transform(textos + [consulta])
    puntajes = (matriz[:-1] @ matriz[-1].T).toarray().ravel()

    orden = np.argsort(puntajes)[::-1]
    vistos: set[str] = set()
    resultados: list[Resultado] = []
    for indice in orden:
        fragmento = corpus.fragmentos[indice]
        if fragmento.documento_id in vistos:
            continue
        vistos.add(fragmento.documento_id)
        resultados.append(
            Resultado(
                fragmento=fragmento,
                puntaje=float(puntajes[indice]),
                posicion=len(resultados),
            )
        )
        if len(resultados) >= limite:
            break
    return resultados
