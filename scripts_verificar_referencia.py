"""Verifica la verdad de referencia de la bateria del Plan B (con reintentos).

La bateria de `scripts_medir_plan_b.py` tiene 10 pares quechua/espanol
"traducidos a mano". Esta fuente los contrasta con Wiktionary en espanol
(que收录 las entradas de quechua) y marca cuales no se sostienen.

Por que importa: si la referencia esta mal, toda la comparacion entre
estrategias mide cuanto se parece una traduccion a una referencia
equivocada, y un diccionario construido para encajar con esa referencia
gana sin merecerlo.

Uso:
    python scripts_verificar_referencia.py
    python scripts_verificar_referencia.py --json salida.json
"""

import argparse
import json
import re
import time
import urllib.parse

import requests

UA = "yachaybot-academic/1.0 (verificacion de corpus, proyecto educativo)"

# (quechua, referencia_de_la_bateria, gloss_quechua_esperado)
CASOS = [
    ("mikhuyanqui", "Como te lavas las manos", "mikhuy = COMER; -nqui = 2sg"),
    ("llaqtanchik", "Como se llama tu pueblo", "llaqta = pueblo; -nchik = 1pl"),
    ("yachaqkunata", "Cuantos hermanos tienes", "yachaq = aprender; hermano = wauqe"),
    ("llamrachiyki", "Donde fue el trabajo de tu padre", "llamk'a = trabajar"),
    ("pachaq", "una manzana en el mercado", "pacha =achiote/amarillo, NO manzana"),
    ("yachayta", "Cuantos años tienes", "yachay = saber/libro; ANIO = wata"),
    ("simita", "el camino bonito", "simi = nariz; CAMINO = ñan/ruta"),
    ("uywa", "una vaca", "uywa = animal domestico"),
    ("wasi", "una casa roja", "wasi = casa; ROJO = puka/ch'umpi"),
    ("qhawayta munani", "Quiero ver un libro", "qhawa = ver; munay = querer"),
]

# Palabras sueltas cuya acepcion hay que confirmar.
GLOSARIOS = [
    "mikhuy", "yachay", "yachaq", "wauqe", "wata", "hayna", "llaqta",
    "pacha", "puka", "huchuy", "uywa", "llamk'a", "qhawa", "munay",
    "sinqira", "imayna", "ruta", "manzana", "simi", "llapan",
]


def api_extract(session, titulo, intentos=4):
    """Consulta la API de Wiktionary con reintentos y espera creciente."""
    url = (
        "https://es.wiktionary.org/w/api.php?action=query&format=json"
        "&prop=extracts&explaintext=1&redirects=1&titles="
        + urllib.parse.quote(titulo)
    )
    for intento in range(intentos):
        try:
            r = session.get(url, timeout=30)
            if r.status_code != 200:
                time.sleep(2 + intento * 2)
                continue
            datos = r.json()
            for _, pagina in datos.get("query", {}).get("pages", {}).items():
                return pagina.get("extract", "")
            return ""
        except Exception:  # noqa: BLE001
            time.sleep(2 + intento * 2)
    return ""


def definiciones(texto, maximo=6):
    """Extrae las definiciones de la entrada, ignorando etymologia y notas."""
    lineas = texto.splitlines()
    found = []
    dentro = False
    for linea in lineas:
        t = linea.strip()
        if re.match(r"^==+\s*(Sustantivo|Verbo|Adjetivo|Adverbio|Pronombre)", t):
            dentro = True
            continue
        if t.startswith("==") and not re.match(r"^==+\s*(Sustantivo|Verbo|Adjetivo|Adverbio|Pronombre)", t):
            dentro = False
            continue
        if dentro and t and not t.startswith(("==", "*", "{|", "|")) and re.search(r"[a-zA-Záéíóúñ]{3,}", t):
            found.append(t[:120])
        if len(found) >= maximo:
            break
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", dest="ruta_json", default="")
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({"User-Agent": UA})

    print("=" * 78)
    print("GLOSARIO: acepcion real de cada palabra (fuente: Wiktionary en espanol)")
    print("=" * 78)
    glosario = {}
    for palabra in GLOSARIOS:
        texto = api_extract(session, palabra)
        glosario[palabra] = definiciones(texto)
        print(f"\n{palabra}:")
        if glosario[palabra]:
            for d in glosario[palabra]:
                print(f"    - {d}")
        else:
            print("    (sin entrada o sin definicion extraible)")
        time.sleep(1.5)

    print("\n" + "=" * 78)
    print("CONTRASTE CON LA REFERENCIA DE LA BATERIA")
    print("=" * 78)
    contraste = []
    for quechua, referencia, nota in CASOS:
        print(f"\n{quechua}")
        print(f"    referencia de la bateria : {referencia!r}")
        print(f"    nota del proyecto        : {nota}")
        base = quechua.rstrip("anquis")
        definiciones_palabra = glosario.get(base, [])
        for d in definiciones_palabra:
            print(f"    wiktionary               : {d}")
        contraste.append(
            {
                "quechua": quechua,
                "referencia_bateria": referencia,
                "nota_proyecto": nota,
                "wiktionary": definiciones_palabra,
            }
        )
        time.sleep(0.8)

    if args.ruta_json:
        with open(args.ruta_json, "w", encoding="utf-8") as f:
            json.dump({"glosario": glosario, "contraste": contraste}, f,
                      ensure_ascii=False, indent=2)
        print(f"\nGuardado en {args.ruta_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
