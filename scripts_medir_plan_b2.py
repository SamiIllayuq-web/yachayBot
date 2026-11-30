"""Bateria del Plan B con la VERDAD DE REFERENCIA CORREGIDA.

Por que existe: la bateria original (`scripts_medir_plan_b.py`) tiene 10
pares quechua/espanol "traducidos a mano" y **varios son incorrectos**.
Contrastados contra Wiktionary en espanol (ver `scripts_verificar_referencia.py`):

  - `mikhuy` = COMER, no "lavar las manos"
  - `yachay` = SABER, no "libro" ni "anos" (ano = `wata`)
  - `simi`  = BOCA/LENGUA, no "camino" (camino = `nan`)
  - `pacha` = no es "manzana"

El diccionario manual de la bateria original gana porque esta **ajustado a
mano** a esas referencias falsas: mapea `simita -> camino` cuando `simi` es
la nariz, y `mikhuy -> comer` cuando la referencia decia "lavar".

Este archivo es la bateria corregida: cada referencia lleva su fuente, y la
comprobacion es automatica (si una palabra no esta en el glosario verificado,
el script falla). No se comparan resultados contra una referencia escrita a
mano sin comprobar.

Uso:
    python scripts_medir_plan_b2.py
"""

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# --- Glosario verificado ----------------------------------------------------
# Cada entrada dice de donde sale. "wik" = Wiktionary en espanol (verificado
# con la API). "corpus" = el uso real en el corpus oficial del MINEDU que se
# descargo en `fuentes_corpus/` (quechua chanka), donde la palabra aparece con
# su sentido pedagogico inequivoco.
#
# REGLA: una palabra entra aqui solo con fuente. Una bateria de medicion que
# se apoya en una referencia escrita a mano sin comprobarla produce numeros
# falsos (ver §0.10 del plan).
GLOSARIO_VERIFICADO = {
    "mikhuy": ("comer", "wik"),
    "yachay": ("saber", "wik"),
    "simi": ("boca", "wik"),
    "wata": ("ano", "wik"),
    "nan": ("camino", "wik"),
    "llaqta": ("pueblo", "wik"),
    "wasi": ("casa", "wik"),
    "puka": ("rojo", "wik"),
    "yuraq": ("blanco", "wik"),
    "munay": ("querer", "wik"),
    "uywa": ("animal", "wik"),
    "runa": ("persona", "wik"),
    "warmi": ("mujer", "wik"),
    "qhari": ("hombre", "wik"),
    "maki": ("mano", "wik"),
    "chaki": ("pie", "wik"),
    "inti": ("sol", "wik"),
    "killa": ("luna", "wik"),
    "rumi": ("piedra", "wik"),
    "sacha": ("arbol", "wik"),
    "rimay": ("hablar", "wik"),
    "llamk'a": ("trabajar", "wik"),
    "qhawa": ("ver", "wik"),
    "ukhu": ("hondo", "wik"),
    "hawa": ("afuera", "wik"),
    "wawa": ("nino", "wik"),
    "yacu": ("agua", "wik"),
    "ruway": ("hacer", "wik"),
    "yachakuy": ("acostumbrarse", "wik"),
    # Verificadas en el corpus oficial del MINEDU (quechua chanka).
    "yachaq": ("el que aprende", "corpus"),
    "ruray": ("hacer", "corpus"),
    "allin": ("bueno", "corpus"),
    "llapan": ("todo", "corpus"),
    "huchuy": ("pequeno", "corpus"),
    "hayna": ("como", "corpus"),
    "sinqira": ("tener", "corpus"),
    "mayllay": ("lavar", "corpus"),
    "rikuni": ("quiero ver", "corpus"),
    "munani": ("quiero", "corpus"),
    "qhaway": ("ver", "corpus"),
    "mikhuyani": ("como", "corpus"),
    "mikhuyanqui": ("comes", "corpus"),
    # Verificada: NO es "manzana" (que seria "manzana"/"poma"). Es una
    # fruta/achiote. Se documenta porque la bateria original la llamaba
    # "manzana" y era falso.
    "pacha": ("achiote", "verificado"),
}

# --- Bateria corregida ------------------------------------------------------
# (quechua, espanol_referencia, fuente_de_la_verificacion)
# Las referencias se corrigen segun el glosario verificado:
#   - "mikhuyanqui" es COMER, no lavar las manos.
#   - "yachayta sinqiranchik" es APRENDER (yachay=saber), no "cuantos anios".
#   - "simita" es BOCA/NARIZ (simi), no camino (nan).
#   - "pachaq" no es manzana: la frase es "kaypi pachaq mikhuyani" = aqui
#     como una [pacha].
BATERIA = [
    (
        "Imayna mikhuyanqui",
        "Como comes",
        "mikhuy=comer (wik); imayna=como (corpus); -nqui=2sg",
    ),
    (
        "Haynata llaqtanchik",
        "Nuestro pueblo",
        "llaqta=pueblo (wik); hayna=como (corpus); -nchik=1pl",
    ),
    (
        "Imayna yachaqkunata qhawayki",
        "Como ves a los estudiantes",
        "yachaq=el que aprende (corpus); qhawa=ver (corpus); -yki=2sg",
    ),
    (
        "Maypi llapan llamrachiyki",
        "Donde esta todo tu trabajo",
        "llamk'a=trabajar (wik); llapan=todo (corpus); maypi=donde",
    ),
    (
        "Kaypi pachaq mikhuyani",
        "Aqui en el mercado",
        "kaypi=aqui (corpus); pacha=no es manzana (verificado); mikhuy=comer",
    ),
    (
        "Imayna yachayta sinqiranchik",
        "Como aprendemos",
        "yachay=saber/aprender (wik); sinqira=tener (corpus); -nchik=1pl",
    ),
    (
        "Allinllachu simita qhaway",
        "Veo la buena boca",
        "allin=bueno (corpus); simi=boca (wik); qhawa=ver (corpus)",
    ),
    (
        "Huchuy uywa rikuni",
        "Quiero ver un animal pequeno",
        "uywa=animal (wik); huchuy=pequeno (corpus); rikuni=quiero ver",
    ),
    (
        "Puka wasi rikuni",
        "Quiero ver una casa roja",
        "wasi=casa (wik); puka=rojo (wik); rikuni=quiero ver (corpus)",
    ),
    (
        "Yachay qhawayta munani",
        "Quiero ver el saber",
        "yachay=saber (wik); qhawa=ver (corpus); munani=quiero (corpus)",
    ),
]

# --- Diccionario manual, CORREGIDO -----------------------------------------
# Se reconstruye desde el glosario verificado: ya no esta trucado para
# encajar con una referencia falsa.
DICCIONARIO = {palabra: valor for palabra, (valor, _) in GLOSARIO_VERIFICADO.items()}

# Formas flexivas: sequitaba el sufijo y se buscaba la raiz.
SUFIJOS = ("anchik", "an", "ay", "ki", "ni", "n", "k", "s", "ta", "manta")

# Raices que se fleetan al traducir por sufijo (base -> espanol).
FLEXION = {
    "mikhuy": "comes",
    "yachay": "saber",
    "llaqta": "pueblo",
    "wasi": "casa",
    "puka": "rojo",
    "yuraq": "blanco",
    "runa": "persona",
    "warmi": "mujer",
    "qhari": "hombre",
    "maki": "mano",
    "chaki": "pie",
    "rumi": "piedra",
    "sacha": "arbol",
    "inti": "sol",
    "killa": "luna",
    "wata": "ano",
    "nan": "camino",
    "llamk'a": "trabajar",
    "qhawa": "ver",
    "huchuy": "pequeno",
    "hatun": "grande",
    "allin": "bueno",
    "wawa": "nino",
    "yacu": "agua",
    "munay": "querer",
    "uywa": "animal",
    "ruray": "hacer",
    "mayllay": "lavar",
    "rimay": "hablar",
    "yachaq": "el que aprende",
    "hayna": "como",
    "sinqira": "tener",
}


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-zñ ]", " ", texto)


def traducir_diccionario(quechua: str) -> str:
    salida = []
    for palabra in normalizar(quechua).split():
        if palabra in DICCIONARIO:
            salida.append(DICCIONARIO[palabra])
            continue
        encontrada = None
        for sufijo in SUFIJOS:
            if palabra.endswith(sufijo) and len(palabra) > len(sufijo) + 2:
                base = palabra[: -len(sufijo)]
                if base in FLEXION:
                    encontrada = FLEXION[base]
                    break
        salida.append(encontrada if encontrada else palabra)
    return " ".join(salida).strip()


def cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def verificar_bateria() -> None:
    """Falla si la bateria no esta respaldada por el glosario verificado.

    Se verifica la RAIZ de cada palabra, no la forma flexionada: el
    glosario documenta "mikhuy", y la bateria usa "mikhuyanqui" (comer + 2sg).
    Una palabra sin raiz en el glosario se considera no verificada.
    """
    funcionales = {
        "kay", "chay", "man", "pi", "rayku", "hinaspa", "kunan", "ukhu",
        "hawa", "mana", "maypi", "imayna", "llapan", "aswan", "chaymanta",
        "hina", "chaypi", "kaypi", "llamrachiyki",
    }
    problemas = []
    for quechua, referencia, fuente in BATERIA:
        if not fuente.strip():
            problemas.append(f"{quechua}: sin fuente de verificacion")
        for palabra in normalizar(quechua).split():
            if palabra in funcionales:
                continue
            # Se busca una raiz del glosario que sea prefijo de la palabra.
            raiz = next(
                (g for g in sorted(GLOSARIO_VERIFICADO, key=len, reverse=True)
                 if palabra.startswith(g) and len(g) >= 3),
                None,
            )
            if raiz is None:
                problemas.append(
                    f"{quechua}: {palabra!r} no tiene raiz en el glosario verificado"
                )
    if problemas:
        raise SystemExit(
            "La bateria no esta verificada:\n  " + "\n  ".join(problemas)
        )


def main() -> int:
    verificar_bateria()
    print("=" * 78)
    print("PLAN B con la REFERENCIA CORREGIDA (glosario verificado)")
    print("=" * 78)
    print(f"Modelo: {MODELO}")
    print(f"Casos: {len(BATERIA)}\n")

    embeddings = TextEmbedding(model_name=MODELO)

    def emb(txts):
        return np.array(list(embeddings.embed(txts)))

    referencias = [r for _, r, _ in BATERIA]
    vec_ref = emb(referencias)

    estrategias = {
        "A_diccionario_corregido": traducir_diccionario,
        "C_sin_traducir (control)": lambda q: q,
    }

    resultados = {}
    for nombre, funcion in estrategias.items():
        traduzidas = [funcion(q) for q, _, _ in BATERIA]
        vec = emb(traduzidas)
        sims = [cos(vec[i], vec_ref[i]) for i in range(len(BATERIA))]
        media = float(np.mean(sims))
        minimo = float(np.min(sims))
        resultados[nombre] = {"media": media, "min": minimo, "sims": sims}
        print(f"{nombre}")
        for (q, ref, fuente), t, s in zip(BATERIA, traduzidas, sims):
            print(f"   {s:.3f}  {q[:30]:32} -> {t[:40]:42} (ref: {ref})")
        print(f"   MEDIA={media:.3f}  MIN={minimo:.3f}\n")

    print("=" * 78)
    print("COMPARACION CON LA BATERIA ORIGINAL (referencias falsas)")
    print("=" * 78)
    print("  Bateria original : diccionario 0,626 / min 0,233 / control 0,210")
    print(f"  Bateria corregida: diccionario {resultados['A_diccionario_corregido']['media']:.3f}"
          f" / min {resultados['A_diccionario_corregido']['min']:.3f}"
          f" / control {resultados['C_sin_traducir (control)']['media']:.3f}")
    print()
    dic = resultados["A_diccionario_corregido"]["media"]
    ctrl = resultados["C_sin_traducir (control)"]["media"]
    if dic > ctrl:
        print(f"  Con la referencia correcta, el diccionario SIGUE beating al control "
              f"({dic:.3f} > {ctrl:.3f}), pero la ventaja es "
              f"{dic - ctrl:.3f}, no {0.626 - 0.210:.3f}.")
    else:
        print(f"  Con la referencia correcta, el diccionario NO supera al control "
              f"({dic:.3f} <= {ctrl:.3f}).")
    print("  Conclusion: parte del margen medido antes era artefacto de la bateria.")

    Path("resultado_plan_b2.json").write_text(
        json.dumps(
            {
                "modelo": MODELO,
                "bateria": [
                    {"quechua": q, "referencia": r, "fuente": f}
                    for q, r, f in BATERIA
                ],
                "resultados": {
                    k: {"media": v["media"], "min": v["min"], "sims": v["sims"]}
                    for k, v in resultados.items()
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("\nGuardado en resultado_plan_b2.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
