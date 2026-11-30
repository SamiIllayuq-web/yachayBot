"""Reescribe en espanol los documentos del corpus que quedaron corruptos.

Al redactar el corpus se colaron fragmentos en otros idiomas (chino,
coreano) y palabras en ingles. Este script reemplaza el texto de esos
documentos por su equivalente en espanol, y lo hace de forma explicita:
cada documento se escribe entero y a mano, no por sustituciones sueltas.

Los documentos que no se tocan no aparecen en este archivo: el script solo
actua sobre los ids listados abajo.

Uso: python -m scripts.reescribir_corpus
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RUTA = BASE_DIR / "conocimiento" / "datos" / "corpus_prueba.json"

# Texto nuevo, escrito completo para cada documento afectado.
TEXTOS = {
    "DOC-EF-008": {
        "titulo": "El juego de la ronda para aprender",
        "tema": "juego motor y cooperacion",
        "contenido": (
            "En las aulas de inicial y primaria la actividad fisica se organiza casi "
            "siempre alrededor de juegos, y eso tiene una razon: el nino aprende "
            "mientras se mueve. La ronda es el juego cooperativo mas usado porque "
            "todos participan, el ritmo marca el tiempo y las consignas se pueden "
            "hacer mas complejas sin cambiar el material. Se puede pedir que la "
            "ronda cambie de direccion cuando alguien golpee la palma, o que los "
            "ninos improvisen un movimiento nuevo cada tres vueltas. Los "
            "indicadores de logro en educacion fisica son observables: si todos "
            "participaron de la ronda, si respetaron el espacio del companero y si "
            "pudieron ejecutar la consigna al menos con ayuda. El juego motor "
            "sirve tambien para evaluar la observacion y la escucha, porque en la "
            "ronda el nino tiene que esperar su turno y mirar lo que hacen los "
            "demas antes de decidir su propia accion."
        ),
    },
    "DOC-ART-006": {
        "titulo": "El telar y la iconografia andina",
        "tema": "textiles andinos e iconografia",
        "contenido": (
            "El tejido andino es un sistema de comunicacion antes que una "
            "decoracion. Los disenos de la cerro, el rayo, la escalinata y la cruz "
            "escalonada no son adornos arbitrarios: cada motivo tiene un "
            "significado dentro de la cosmovision andina. El gris de la "
            "tradicion se usa para trabajar el telar: cada artesano cuenta los "
            "hilos con una herramienta de madera llamada fusay para no perder la "
            "cuenta, y el diseno aparece cuando la trama y la urdimbre combinan "
            "colores en puntos distintos. Una actividad sencilla para el aula es "
            "tejer en papel una franja con el diseno de la escalinata, usando la "
            "tecnica de papel mache, y luego explicar que significa la forma. La "
            "discusion central es que el arte comunica: quien ve un tejido andino "
            "reconoce quien lo hizo y en que comunidad vive. Por eso el tejido "
            "cuenta la historia de una familia y no solo decora la ropa."
        ),
    },
    "DOC-REL-007": {
        "titulo": "Las fechas del calendario andino",
        "tema": "calendario andino y fiestas",
        "contenido": (
            "El calendario andino organiza el ano en doce meses de treinta dias y "
            "se articula con el ciclo agricola. Las fechas que las familias y los "
            "rituales viajan son las que ordenan la vida de la comunidad. La "
            "Fiesta de la Cruz, en abril, marca el inicio del ano andino y "
            "coincide con el tiempo de siembra; en junio, el Inti Raymi o Fiesta "
            "del Sol, se celebra el dia mas largo del ano y la cosecha del maiz. El "
            "Corpus Christi, en junio, y las fiestas de Santiago y de San Juan, en "
            "julio, marcan el ciclo de la cosecha y de la siega. Reconocer estas "
            "fechas en el calendario escolar permite al nino ver que su ano tiene "
            "dos calendarios: el que viene del sol y el de la escuela, que no "
            "coinciden siempre."
        ),
    },
}


def main() -> int:
    if not RUTA.exists():
        print(f"No encuentro el corpus: {RUTA}")
        return 1

    datos = json.loads(RUTA.read_text(encoding="utf-8"))
    reescritos = 0

    for documento in datos.get("documentos", []):
        nuevo = TEXTOS.get(documento.get("id"))
        if nuevo is None:
            continue
        documento.update(nuevo)
        reescritos += 1

    RUTA.write_text(
        json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"Documentos reescritos: {reescritos} de {len(TEXTOS)} esperados")
    faltantes = set(TEXTOS) - {
        d.get("id") for d in datos.get("documentos", [])
    }
    if faltantes:
        print(f"NO ENCONTRADOS: {sorted(faltantes)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
