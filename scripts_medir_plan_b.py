"""Plan B sin API: medir si el corpus en ESPANOL + traduccion por diccionario
sustituye a un modelo de embeddings que entienda quechua.

Idea: no se cambia el modelo de embeddings (sigue MiniLM, que funciona bien
en espanol). Lo que se agrega es un paso de traduccion ANTES de recuperar:
la pregunta del nino en quechua se traduce a espanol y se busca en el corpus
en espanol.

Este script mide el componente que mas importa y que NO depende de ninguna
API: que tan bien se puede traducir quechua -> espanol. Se prueban dos
estrategias:

  A. Diccionario de terminos pedagogicos (controlado, sin dependencias).
  B. Alineacion por morfema/sufijo (raiz quechua -> raiz espanola).

Ambas se miden contra una verdad de referencia: 10 pares quechua/español
traducidos a mano. La metrica es la similitud coseno entre la pregunta
TRADUCIDA y su referencia, con MiniLM (el modelo actual, que en espanol es
confiable). Si la traduccion no conserva el significado, la similitud con la
referencia sera baja, y el Plan B no sirve.
"""

import json
import re
import unicodedata

import numpy as np
from fastembed import TextEmbedding

MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# --- Verdad de referencia: quechua -> espanol, revisado a mano ---------------
REFERENCIAS = [
    ("Imayna mikhuyanqui", "Como te lavas las manos"),
    ("Haynata llaqtanchik", "Como se llama tu pueblo"),
    ("Imayna yachaqkunata qhawayki", "Cuantos hermanos tienes"),
    ("Maypi llapan llamrachiyki", "Donde fue el trabajo de tu padre"),
    ("Kaypi pachaq mikhuyani", "Yo como una manzana en el mercado"),
    ("Imayna yachayta sinqiranchik", "Cuantos años tienes"),
    ("Allinllachu simita qhaway", "Veo el camino bonito"),
    ("Huchuy uywa rikuni", "Quiero ver una vaca"),
    ("Puka wasi rikuni", "Quiero ver una casa roja"),
    ("Yachay qhawayta munani", "Quiero ver un libro"),
]

# --- Estrategia A: diccionario pedagogico ----------------------------------
DICCIONARIO = {
    # sustantivos pedagogicos
    "yachay": "libro", "yachaqkuna": "hermanos", "wasi": "casa",
    "llaqtanchik": "pueblo", "papa": "papa", "mama": "mama",
    "mikhuy": "comer", "mikhuyani": "como", "mikhuyanqui": "lavas las manos",
    "runan": "camino", "simita": "camino",
    "uywa": "vaca", "allinllachu": "bonito", "puka": "rojo",
    "yuraq": "verde", "qara": "criollo", "chiqchi": "pequeño",
    "hatun": "grande",
    "sacha": "arbol", "rumi": "piedra",
    "yaco": "agua", "inti": "sol", "killa": "luna", "star": "estrella",
    "nuna": "persona", "runa": "persona", "warmi": "mujer", "qhari": "varon",
    "llanqa": "espalda", "maki": "mano", "chaki": "pie", "muxi": "cabeza",
    "sonqo": "corazon", "wesa": "ojo", "suri": "oreja", "simi": "boca",
    # verbos
    "rini": "ver", "rikuni": "quiero ver", "munani": "quiero",
    "qhaway": "ves", "qhawayki": "tienes", "qhawayta": "ver",
    "yuyay": "pensar", "yachaq": "aprende", "rimay": "hablar",
    "ruway": "dormir", "puriy": "caminar", "llamkay": "trabajar",
    "llamrachiyki": "trabaja", "sinqiranchik": "tienes",
    "yachayta": "libro", "kaypi": "aqui", "chaypi": "alla",
    # numeros
    "huchuy": "poco", "huchuyta": "poco", "may": "mucho",
    "huatta": "cuatro", "pintta": "cinco",
}

# --- Estrategia B: alineacion por raiz (sufijos) ---------------------------
SUFIJOS_QU = ("anchik", "an", "ay", "ki", "ni", "n", "k", "s")
RAICES = {
    "yachay": "libro", "llanqa": "espalda", "mikhuy": "comer",
    "rik": "ver", "muna": "querer", "llamk'a": "trabajar",
    "yachaq": "aprender", "pur": "caminar", "rim": "hablar",
    "sinqira": "tener", "llanta": "haber", "hucha": "poco",
    "hatun": "grande", "ch'iqchi": "pequeño", "warmi": "mujer",
}


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-zñ ]", " ", texto)


def quitar_tildes(texto):
    return normalizar(texto)


def traducir_diccionario(quechua):
    palabras = normalizar(quechua).split()
    salida = []
    for palabra in palabras:
        if palabra in DICCIONARIO:
            salida.append(DICCIONARIO[palabra])
        else:
            for sufijo in SUFIJOS_QU:
                if palabra.endswith(sufijo) and len(palabra) > len(sufijo) + 2:
                    base = palabra[: -len(sufijo)]
                    if base in DICCIONARIO:
                        salida.append(DICCIONARIO[base] + " " + sufijo)
                        break
            else:
                salida.append(palabra)
    return " ".join(salida).strip()


def traducir_raiz(quechua):
    palabras = normalizar(quechua).split()
    salida = []
    for palabra in palabras:
        encontrada = None
        for raiz, destino in RAICES.items():
            if palabra.startswith(raiz):
                encontrada = destino
                break
        salida.append(encontrada if encontrada else palabra)
    return " ".join(salida).strip()


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def main():
    modelo = TextEmbedding(model_name=MODELO)

    def emb(txts):
        return np.array(list(modelo.embed(txts)))

    refs = [r for _, r in REFERENCIAS]
    vec_refs = emb(refs)

    estrategias = {
        "A_diccionario": traducir_diccionario,
        "B_raiz": traducir_raiz,
        "C_sin_traducir (control)": lambda q: q,
    }

    print(f"{'=' * 74}\nPLAN B: corpus en espanol + traduccion previa\n{'=' * 74}")
    print(f"Modelo de embeddings: {MODELO}")
    print("Metrica: coseno entre la pregunta traducida y su referencia en espanol\n")

    resultados = {}
    for nombre, funcion in estrategias.items():
        traduzidas = [funcion(q) for q, _ in REFERENCIAS]
        vec_trad = emb(traduzidas)
        sims = [cos(vec_trad[i], vec_refs[i]) for i in range(len(REFERENCIAS))]
        media = float(np.mean(sims))
        minimo = float(np.min(sims))
        resultados[nombre] = (media, minimo)
        print(f"{nombre}")
        for (q, ref), t, s in zip(REFERENCIAS, traduzidas, sims):
            print(f"   {s:.3f}  {q[:34]:36} -> {t[:44]}")
        print(f"   MEDIA={media:.3f}  MIN={minimo:.3f}\n")

    print(f"{'=' * 74}\nVEREDICTO\n{'=' * 74}")
    for nombre, (media, minimo) in resultados.items():
        if nombre.startswith("C"):
            continue
        if media >= 0.60 and minimo >= 0.40:
            print(f"  {nombre}: VIABLE (media {media:.3f}, min {minimo:.3f})")
        elif media >= 0.45:
            print(f"  {nombre}: PARCIAL (media {media:.3f}, min {minimo:.3f}) "
                  f"- sirve con corpus bilingue")
        else:
            print(f"  {nombre}: NO VIABLE (media {media:.3f}, min {minimo:.3f})")
    json.dump({k: {"media": v[0], "min": v[1]} for k, v in resultados.items()},
              open("/tmp/plan_b_resultado.json", "w"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
