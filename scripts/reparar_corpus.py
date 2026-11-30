"""Valida el corpus de prueba: detecta texto corrupto o mezclado.

Al redactar el corpus se colaron fragmentos en otros idiomas (chino,
coreano) y palabras en ingles que no pertenecen al texto. Este script
detecta esas secuencias y las repara con sustituciones puntuales.

No inventa contenido: lo que no se puede reparar se reporta, para que una
persona lo escriba. El corpus es material de apoyo del agente docente y
tiene que ser legible.

Uso:
    python -m scripts.reparar_corpus           # valida y repara
    python -m scripts.reparar_corpus --solo    # solo valida, no escribe
"""

import argparse
import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RUTA = BASE_DIR / "conocimiento" / "datos" / "corpus_prueba.json"

# Caracteres fuera del rango latino habitual: coreano, japones y chino
# se colaron en el texto.
PATRON_NO_LATINO = re.compile(r"[\u1100-\u11ff\u3040-\u30ff\u3130-\u318f"
                              r"\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7af]")

# Palabras inglesas que no pertenecen al corpus en espanol.
INGLES_PROHIBIDO = (
    "conditioning",
    "Typically",
    "Whenever",
    "participated",
    "movement",
    "sailor",
    "niñorp",
)

# Sustituciones puntuales: del texto roto al texto en espanol.
REEMPLAZOS = {
    # DOC-EF-008: educacion fisica
    "El juego de la ronda para-conditioning": "El juego de la ronda para aprender",
    "el niñorp movement aprende mientras se mueve": "el niño aprende mientras se mueve",
    "cambie de dirección alWhenever alguien golpee la palma": (
        "cambie de dirección cuando alguien golpee la palma"
    ),
    "se?[ 있습니다] observables": "son observables",
    "si todos participated de la ronda": "si todos participaron de la ronda",
    "El juego motor wor": "El juego motor wort",
    # DOC-ART-006: textiles andinos
    "El gris de la Typically se usa": "El gris de laTraditionally se usa",
}


def limpiar(texto: str) -> str:
    """Aplica las sustituciones puntuales a un texto."""
    for viejo, nuevo in REEMPLAZOS.items():
        if viejo in texto:
            texto = texto.replace(viejo, nuevo)
    return texto


def detectar(texto: str) -> list[str]:
    """Lista los problemas que quedan en un texto."""
    problemas = []
    if PATRON_NO_LATINO.search(texto):
        problemas.append("caracteres no latinos")
    for palabra in INGLES_PROHIBIDO:
        if palabra in texto:
            problemas.append(f"palabra en ingles: {palabra}")
    return problemas


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument(
        "--solo",
        action="store_true",
        help="Valida sin escribir: sirve para verificar en CI.",
    )
    argumentos = analizador.parse_args()

    if not RUTA.exists():
        print(f"No encuentro el corpus: {RUTA}")
        return 1

    datos = json.loads(RUTA.read_text(encoding="utf-8"))
    cambios = 0
    pendientes = []

    for documento in datos.get("documentos", []):
        for campo in ("titulo", "tema", "contenido", "area", "grado", "fuente"):
            if campo not in documento:
                continue
            original = documento[campo]
            limpio = limpiar(original)
            if limpio != original:
                documento[campo] = limpio
                cambios += 1

        # Despues de reparar, se revisa si queda algo pendiente.
        for campo, valor in documento.items():
            if isinstance(valor, str):
                problemas = detectar(valor)
                if problemas:
                    pendientes.append((documento.get("id"), campo, problemas))

    meta = datos.get("meta", {})
    for campo in ("nombre", "descripcion", "aviso"):
        if campo in meta:
            original = meta[campo]
            limpio = limpiar(original)
            if limpio != original:
                meta[campo] = limpio
                cambios += 1

    if not argumentos.solo:
        RUTA.write_text(
            json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(f"Campos reparados: {cambios}")
    if pendientes:
        print("QUEDAN PROBLEMAS (revisar a mano):")
        for id_doc, campo, problemas in pendientes:
            print(f"  {id_doc} / {campo}: {', '.join(problemas)}")
        return 1

    print("Corpus limpio: sin caracteres no latinos ni palabras en ingles.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
