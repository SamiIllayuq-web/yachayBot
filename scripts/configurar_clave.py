"""Prepara la clave del proveedor para el servidor local.

El servidor lee la clave de `clave.txt` (o de la variable de entorno). Este
script copia la clave de MiniMax o de Groq desde el entorno o desde el
archivo de credenciales de Hermes, sin imprimirla nunca.

Uso:
    python -m scripts.configurar_clave minimax
    python -m scripts.configurar_clave groq
    python -m scripts.configurar_clave --verificar
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ARCHIVO_CLAVE = BASE_DIR / "clave.txt"
ARCHIVO_HERMES = Path.home() / ".hermes" / ".env"

ORIGENES = {
    "minimax": ("MINIMAX_API_KEY", "https://api.minimax.io"),
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1"),
}


def leer_de_hermes(nombre_variable: str) -> str:
    """Busca la variable en el .env de Hermes (no lo imprime)."""
    if not ARCHIVO_HERMES.exists():
        return ""
    for linea in ARCHIVO_HERMES.read_text(encoding="utf-8", errors="ignore").splitlines():
        if linea.strip().startswith(f"{nombre_variable}="):
            valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
            if valor:
                return valor
    return ""


def obtener_clave(proveedor: str) -> str:
    nombre_variable, _ = ORIGENES[proveedor]
    clave = os.environ.get(nombre_variable, "").strip()
    if clave:
        return clave
    return leer_de_hermes(nombre_variable)


def verificar() -> int:
    """Muestra que clave hay configurada, sin revelar su valor."""
    print("Estado de las claves:")
    for proveedor, (variable, url) in ORIGENES.items():
        en_entorno = bool(os.environ.get(variable, "").strip())
        en_archivo = False
        if ARCHIVO_CLAVE.exists():
            contenido = ARCHIVO_CLAVE.read_text(encoding="utf-8", errors="ignore")
            # El archivo guarda "proveedor=clave" o la clave sola.
            en_archivo = contenido.strip() != ""
        desde_hermes = bool(leer_de_hermes(variable))
        print(f"  {proveedor:8} variable={variable}")
        print(f"           en el entorno: {'si' if en_entorno else 'no'}")
        print(f"           en clave.txt:  {'si' if en_archivo else 'no'}")
        print(f"           en Hermes:     {'si' if desde_hermes else 'no'}")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print("Uso: python -m scripts.configurar_clave [minimax|groq|--verificar]")
        return 1

    opcion = sys.argv[1].lower()
    if opcion in ("--verificar", "-v"):
        return verificar()

    if opcion not in ORIGENES:
        print(f"Proveedor desconocido: {opcion}")
        print("Use: minimax, groq o --verificar")
        return 1

    variable, url = ORIGENES[opcion]
    clave = obtener_clave(opcion)
    if not clave:
        print(f"No se encontro {variable} ni en el entorno ni en Hermes.")
        return 1

    # Se guarda "proveedor=clave" para que el servidor sepa a quien pertenece.
    ARCHIVO_CLAVE.write_text(f"{opcion}={clave}\n", encoding="utf-8")
    try:
        os.chmod(ARCHIVO_CLAVE, 0o600)
    except OSError:
        pass

    print(f"Clave de {opcion} guardada en {ARCHIVO_CLAVE}")
    print(f"  Variable: {variable}")
    print(f"  Servidor: {url}")
    print(f"  Longitud: {len(clave)} caracteres")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
