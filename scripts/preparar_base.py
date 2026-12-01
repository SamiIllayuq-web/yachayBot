"""Prepara la base de PostgreSQL de YACHAYBOT.

El servidor espera que la base exista y tenga el esquema. Este script hace
los tres pasos que el docente haria a mano en `psql`, pero en un comando que
se puede repetir sin romperse:

1. Crear la base `yachaybot` si no existe (y la de pruebas, opcional).
2. Aplicar el esquema con Alembic (`alembic upgrade head`).
3. Cargar los 25 datos de prueba de la base limpia (20 en quechua + 5 en
   espanol) e informar de los conteos.

No hace falta tener `psql` en el PATH: la conexion la abre SQLAlchemy con
el driver `psycopg` v3, que ya es dependencia del proyecto.

Uso:
    python -m scripts.preparar_base
    python -m scripts.preparar_base --sin-migrar-datos
    python -m scripts.preparar_base --base yachaybot_prueba
"""

import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from almacen.config import url_datos  # noqa: E402

# Base de mantenimiento: se conecta al servidor postgres para poder ejecutar
# `CREATE DATABASE`, que no se puede hacer dentro de la base destino.
BASE_MANTENIMIENTO = "postgres"


def _componentes(url: str) -> tuple[str, str, str]:
    """Devuelve (servidor, puerto, base) a partir de una URL de SQLAlchemy."""
    analizado = make_url(url)
    return (
        analizado.host or "127.0.0.1",
        str(analizado.port or 5432),
        (analizado.database or "yachaybot").strip("/"),
    )


def _url_de_mantenimiento(url: str) -> str:
    """URL contra la base `postgres` del mismo servidor y con el mismo rol."""
    analizado = make_url(url)
    return analizado.set(database=BASE_MANTENIMIENTO).render_as_string(hide_password=False)


def base_existe(url: str) -> bool:
    """Comprueba si la base destino ya existe en el servidor."""
    motor = create_engine(_url_de_mantenimiento(url), future=True, isolation_level="AUTOCOMMIT")
    try:
        with motor.connect() as conexion:
            existe = conexion.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :nombre"),
                {"nombre": _componentes(url)[2]},
            ).scalar()
        return bool(existe)
    finally:
        motor.dispose()


def crear_base(url: str) -> bool:
    """Crea la base destino si falta. Devuelve True si se creo."""
    if base_existe(url):
        return False

    motor = create_engine(_url_de_mantenimiento(url), future=True, isolation_level="AUTOCOMMIT")
    try:
        with motor.connect() as conexion:
            # El nombre no se puede parametrizar en un CREATE DATABASE: se
            # valida contra un patron estricto antes de interpolarlo.
            nombre = _componentes(url)[2]
            if not nombre.replace("_", "").isalnum():
                raise ValueError(f"Nombre de base no valido: {nombre!r}")
            conexion.execute(text(f'CREATE DATABASE "{nombre}"'))
    finally:
        motor.dispose()
    return True


def aplicar_esquema(url: str) -> None:
    """Ejecuta `alembic upgrade head` contra la base indicada.

    `alembic/env.py` resuelve la URL desde `almacen/config.py`, es decir, de
    la variable `YACHAYBOT_DB_URL`. Por eso la base destino se fija de forma
    temporal en el entorno en vez de pasar la URL por la configuracion de
    Alembic: si se pasara solo por ahi, `env.py` la sobreescribiria y el
    esquema se aplicaria en la base equivocada sin avisar.
    """
    from alembic import command
    from alembic.config import Config

    config = Config(str(BASE_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BASE_DIR / "alembic"))

    url_previa = os.environ.get("YACHAYBOT_DB_URL")
    os.environ["YACHAYBOT_DB_URL"] = url
    try:
        command.upgrade(config, "head")
    finally:
        if url_previa is None:
            os.environ.pop("YACHAYBOT_DB_URL", None)
        else:
            os.environ["YACHAYBOT_DB_URL"] = url_previa


def tabla_existe(url: str) -> bool:
    """Comprueba que la tabla `interacciones` existe en la base indicada."""
    motor = create_engine(url, future=True)
    try:
        with motor.connect() as conexion:
            existe = conexion.execute(
                text("SELECT to_regclass('public.interacciones')")
            ).scalar()
        return existe is not None
    finally:
        motor.dispose()


def contar_interacciones(url: str) -> int:
    """Devuelve cuantas interacciones hay en la base."""
    motor = create_engine(url, future=True)
    try:
        with motor.connect() as conexion:
            total = conexion.execute(text("SELECT COUNT(*) FROM interacciones")).scalar()
        return int(total or 0)
    finally:
        motor.dispose()


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument(
        "--base",
        default=None,
        help="Nombre de la base destino. Por defecto, la de YACHAYBOT_DB_URL.",
    )
    analizador.add_argument(
        "--sin-migrar-datos",
        action="store_true",
        help="No carga los datos de prueba (deja la base vacia).",
    )
    argumentos = analizador.parse_args()

    url = url_datos()
    if argumentos.base:
        url = make_url(url).set(database=argumentos.base).render_as_string(
            hide_password=False
        )

    servidor, puerto, base = _componentes(url)
    print("=" * 60)
    print("  YACHAYBOT - PREPARACION DE LA BASE DE DATOS")
    print("=" * 60)
    print(f"Servidor : {servidor}:{puerto}")
    print(f"Base     : {base}")
    print()

    try:
        creada = crear_base(url)
    except Exception as error:
        print(f"ERROR al conectar con PostgreSQL en {servidor}:{puerto}")
        print(f"       {error}")
        print()
        print("Revisa que el servicio de PostgreSQL este arrancado y que")
        print("la variable YACHAYBOT_DB_URL apunte al servidor correcto.")
        return 1

    print(f"[OK] Base '{base}' " + ("creada." if creada else "ya existia."))

    try:
        aplicar_esquema(url)
    except Exception as error:
        print(f"ERROR aplicando el esquema con Alembic: {error}")
        return 1

    # Alembic puede aplicarse sobre otra base si la URL no llego donde
    # correspondia: se verifica la tabla antes de dar el visto bueno.
    if not tabla_existe(url):
        print(f"ERROR: la tabla 'interacciones' no existe en la base '{base}'.")
        print("       El esquema se aplico en otra base. Revisa YACHAYBOT_DB_URL.")
        return 1
    print("[OK] Esquema aplicado (alembic upgrade head).")

    if not argumentos.sin_migrar_datos:
        print()
        print("Cargando los datos de prueba de la base limpia (25 filas)...")
        try:
            from scripts.generar_datos_prueba import generar_registros_base_limpia

            from almacen.esquema import Interaccion
            from almacen.repositorio import RepositorioInteracciones
            from almacen.sesiones import sesion_datos
            from sqlalchemy import delete

            with sesion_datos() as sesion:
                repositorio = RepositorioInteracciones(sesion)
                if repositorio.contar():
                    sesion.execute(delete(Interaccion))
                    sesion.flush()
                for registro in generar_registros_base_limpia():
                    repositorio.registrar(registro)
                sesion.commit()
            print("[OK] 25 filas cargadas (20 en quechua + 5 en espanol).")
        except Exception as error:
            print(f"ERROR cargando los datos de prueba: {error}")
            return 1

    try:
        total = contar_interacciones(url)
    except Exception as error:
        print(f"AVISO: no se pudo contar las interacciones: {error}")
        total = -1

    print()
    print("-" * 60)
    print(f"Interacciones registradas: {total}")
    print("-" * 60)
    print("Listo. Ahora arranca el servidor con:")
    print("  .venv/bin/python server.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
