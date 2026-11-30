"""Extrae material de lectura en quechua de los PDF oficiales del MINEDU.

Los PDF descargados en `fuentes_corpus/` son los "Rimana" de Comunicacion
(quechua chanka) y otros materiales EIB del Ministerio de Educacion. Son
material oficial: la fuente del corpus, no texto inventado.

Este script:
  1. extrae el texto pagina por pagina,
  2. descarta las paginas que no son lectura en quechua (portadas,
     sumarios, actividades con respuestas sueltas),
  3. deja las paginas que son texto continuo en quechua chanka,
  4. escribe un JSON con el texto y la procedencia (archivo + pagina).

El filtro de idioma usa palabras funcionales del quechua chanka que
aparecen en cualquier texto continuo ("kay", "chay", "man", "runa", "pi",
"llapan", "aswan", "chaymanta", "hinaspa"). No busca significado: busca
que el texto sea quechua.

Uso:
    python scripts_extraer_quechua.py
    python scripts_extraer_quechua.py --salida corpus_quechua.json
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Palabras funcionales del quechua (chanka/huancavelica). No aparecen en un
# texto espanol normal, y estan en CADA pagina de lectura en quechua.
# Son la senal: cuenta de cuantas hay, no si aparece alguna.
MARCAS_QUECHUA = [
    "kay", "chay", "man", "pi", "rayku", "llapan", "aswan", "chaymanta",
    "hinaspa", "hina", "kunan", "ukhu", "hawa", "mana", "maypi", "imayna",
    "mikhuy", "pukuy", "ruway", "puriny", "yachay", "rimay", "qillay",
    "uyariy", "rikuy", "llamk'a", "ruray", "mayllay", "yachakuy", "tarpuy",
    "ruran", "kawsay", "warmi", "qhari", "wawa", "sipas", "wasi", "llaqta",
    "runa", "yuraq", "puka", "allin", "huchuy", "hatun", "ñawpa", "huri",
    "qhipa", "inti", "killa", "wata", "pacha", "yacu", "mayu", "rumi",
    "sacha", "wayra", "nieve", "para", "chiri", "oqsha", "wayra", "para",
]

# Palabras del espanol que delatan una pagina que NO es lectura en quechua.
# Se cuentan por presencia: el pie de pagina de los Rimana trae "Comunicacion"
# y "Ministerio de Educacion" en todas las paginas, asi que no sirven para
# discriminar. Solo se filtran si la pagina es ademas pobre en quechua.
MARCAS_ESPANOL = [
    "el niño", "la niña", "aprende", "cuaderno de trabajo", "distribuido gratuitamente",
    "prohibida su venta", "el siguiente texto", "lee el texto", "responde:",
]

# Una pagina es lectura en quechua si tiene estas marcas funcionales.
UMBRAL_MARCAS = 5

MAX_PAGINAS = 260


def texto_pagina(ruta: Path, pagina: int) -> str:
    """Devuelve el texto de una pagina del PDF ("" si no hay)."""
    try:
        salida = subprocess.run(
            ["pdftotext", "-f", str(pagina), "-l", str(pagina), str(ruta), "-"],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return salida.stdout.decode("utf-8", errors="ignore")


def normalizar(texto: str) -> str:
    texto = texto.replace("­", "")  # soft hyphen
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def reparar_espaciado(texto: str) -> str:
    """Junta las letras que el PDF separa por el tracking del diseño.

    Los titulos del MINEDU usan espaciado amplio entre letras ("S iminchikta
    allinta riqsisunchik"), que al extraer texto queda como letras sueltas.
    En el cuerpo de lectura esa separacion no existe: se comprueba que la
    palabra pegada exista en el texto.

    Regla: una secuencia de 2-6 letras sueltas separadas por un espacio se
    pega SOLO si al pegarla aparece una palabra real del documento. Asi no
    se tocan los numeros de pagina ("1 0 4") ni los codigos.
    """
    # Palabras que ya aparecen pegadas en el documento: candidatas validas.
    existentes = set(re.findall(r"[A-Za-zñÁÉÍÓÚáéíóú]{3,}", texto))

    def pegar(m: re.Match) -> str:
        letras = m.group(0).split()
        if len(letras) < 2 or len(letras) > 8:
            return m.group(0)
        pegada = "".join(letras)
        if pegada.lower() in existentes:
            return pegada
        return m.group(0)

    # Solo secuencias de 2+ letras sueltas (no numeros de pagina).
    patron = re.compile(r"(?<![A-Za-zñÁÉÍÓÚáéíóú0-9])((?:[A-Za-zñÁÉÍÓÚáéíóú]\s+){1,7}[A-Za-zñÁÉÍÓÚáéíóú])(?![A-Za-zñÁÉÍÓÚáéíóú0-9])")
    return patron.sub(pegar, texto)


def es_lectura_quechua(texto: str) -> tuple:
    """Dice si la pagina es lectura en quechua y devuelve un puntaje.

    El criterio es la DENSIDAD de palabras funcionales del quechua. El pie
    de pagina de los Rimana trae espanol en todas las paginas ("Comunicacion",
    "Ministerio de Educacion"), asi que una pagina con mucho espanol de pie
    pero con quechua en el cuerpo sigue siendo lectura en quechua.
    """
    limpio = texto.lower()
    marcas_q = sum(
        1 for m in MARCAS_QUECHUA
        if re.search(rf"\b{re.escape(m)}\b", limpio)
    )
    marcas_e = sum(1 for m in MARCAS_ESPANOL if m in limpio)
    es_qu = marcas_q >= UMBRAL_MARCAS and marcas_e <= 2
    return es_qu, marcas_q


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carpeta", default=str(BASE_DIR / "fuentes_corpus"))
    parser.add_argument("--salida", default=str(BASE_DIR / "corpus_quechua_minedu.json"))
    args = parser.parse_args()

    carpeta = Path(args.carpeta)
    pdfs = sorted(carpeta.glob("*.pdf"))
    if not pdfs:
        print(f"No hay PDF en {carpeta}")
        return 1

    documentos = []
    total_paginas_quechua = 0
    for pdf in pdfs:
        # Se identifica el documento por su primera pagina.
        cabecera = texto_pagina(pdf, 1)[:400]
        titulo = " ".join(cabecera.split()[:14])
        paginas = []
        for pagina in range(1, MAX_PAGINAS + 1):
            cruda = texto_pagina(pdf, pagina)
            if not cruda.strip():
                break
            texto = normalizar(cruda)
            texto = reparar_espaciado(texto)
            if len(texto) < 350:
                continue
            es_qu, marcas = es_lectura_quechua(texto)
            if not es_qu:
                continue
            paginas.append(
                {
                    "pagina": pagina,
                    "marcas_quechua": marcas,
                    "texto": texto,
                }
            )
        if paginas:
            documentos.append(
                {
                    "archivo": pdf.name,
                    "titulo": titulo,
                    "paginas_quechua": len(paginas),
                    "caracteres": sum(len(p["texto"]) for p in paginas),
                    "paginas": paginas,
                }
            )
            total_paginas_quechua += len(paginas)
            print(f"{pdf.name:16} paginas con lectura en quechua: {len(paginas):3} "
                  f"({sum(len(p['texto']) for p in paginas):>7} caracteres)")
        else:
            print(f"{pdf.name:16} sin lectura en quechua detectable")

    salida = {
        "meta": {
            "descripcion": (
                "Texto extraido de los PDF oficiales del MINEDU (material EIB, "
                "quechua chanka). Cada pagina conserva su procedencia "
                "(archivo y numero de pagina) para poder citarla."
            ),
            "licencia": "Material oficial del Ministerio de Educacion del Peru (Uso Educativo).",
            "documentos": len(documentos),
            "paginas_quechua": total_paginas_quechua,
        },
        "documentos": documentos,
    }
    Path(args.salida).write_text(
        json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"\nTotal: {total_paginas_quechua} paginas de lectura en quechua.")
    print(f"Guardado en {args.salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
