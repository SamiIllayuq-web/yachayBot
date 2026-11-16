"""Escribe los scripts .bat de YACHAYBOT con finales de linea CRLF.

Windows ejecuta los `.bat` con terminadores CRLF: un archivo con LF puro
funciona casi siempre, pero rompe `goto`, `label` y las comparaciones con
`if errorlevel`. Ademas la consola usa cp437/cp850, asi que el cuerpo debe
ser ASCII sin acentos.

Este helper deja los scripts en el formato correcto y verificable, en vez de
depender de que el editor los guarde bien.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def escribir_bat(ruta: Path, contenido: str) -> bool:
    """Escribe un `.bat` con CRLF y solo ASCII. Devuelve True si cambio."""
    limpio = contenido.replace("\r\n", "\n").replace("\r", "\n")
    if not limpio.endswith("\n"):
        limpio += "\n"

    # ASCII sin acentos: la consola de Windows usa cp437/cp850.
    limpio = limpio.encode("ascii", errors="replace").decode("ascii")
    final = limpio.replace("\n", "\r\n")

    if ruta.exists() and ruta.read_bytes() == final.encode("ascii"):
        return False

    ruta.write_bytes(final.encode("ascii"))
    return True


def main() -> int:
    if len(sys.argv) < 2:
        print("Uso: python -m scripts.escribir_bat <archivo.bat> [...]")
        print("El contenido se lee de la entrada estandar.")
        return 1

    for nombre in sys.argv[1:]:
        ruta = BASE_DIR / nombre
        contenido = sys.stdin.read()
        cambio = escribir_bat(ruta, contenido)
        print(f"{'escrito' if cambio else 'sin cambios'}: {nombre}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
