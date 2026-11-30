"""Comprobacion del entorno de Python disponible en esta maquina."""
import importlib
import sys

print("python:", sys.version.split()[0])
for nombre in ("numpy", "flask", "sqlalchemy", "psycopg", "fastembed",
                "sklearn", "alembic", "onnxruntime", "piper"):
    try:
        mod = importlib.import_module(nombre)
        version = getattr(mod, "__version__", "?")
        print(f"  OK   {nombre:14} {version}")
    except Exception as exc:  # noqa: BLE001
        print(f"  FALTA {nombre:14} {type(exc).__name__}")
