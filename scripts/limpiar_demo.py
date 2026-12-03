#!/usr/bin/env python3
"""Limpia las filas que dejo una demo, sin depender de los ids.

POR QUE NO "delete where id > 25"
--------------------------------
Los ids de la base limpia NO son 1-25. Cuando la base se borro y se recreo
(R2, 2025-12-01) la secuencia de PostgreSQL seguia desde donde iba: las 25
filas quedaron con ids 159-183. El criterio "id > 25" que documentaba el
firmware borraba las 25 filas BUENAS y dejaba la base vacia. Medido.

El criterio correcto: las 25 filas de prueba son las 25 MAS ANTIGUAS por
fecha, porque `scripts/generar_datos_prueba.py` las siembra hacia atras en
el tiempo. Todo lo posterior es de la demo.

Uso:
    python3 scripts/limpiar_demo.py              # borra las filas de la demo
    python3 scripts/limpiar_demo.py --simular    # solo dice que borraria
    python3 scripts/limpiar_demo.py --base yachaybot_test
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

FILAS_DE_PRUEBA = 25


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument(
        "--simular",
        action="store_true",
        help="No borra nada: solo muestra cuantas filas se borrarian.",
    )
    analizador.add_argument("--base", default=None, help="Base destino.")
    argumentos = analizador.parse_args()

    from sqlalchemy import create_engine, text

    from almacen.config import url_datos

    url = url_datos()
    if argumentos.base:
        from sqlalchemy.engine import make_url

        url = make_url(url).set(database=argumentos.base).render_as_string(
            hide_password=False
        )

    motor = create_engine(url, future=True)
    try:
        with motor.begin() as conexion:
            total = conexion.execute(
                text("SELECT COUNT(*) FROM interacciones")
            ).scalar() or 0

            # Las 25 de prueba: las mas antiguas por fecha.
            # El desempate por id evita que dos filas del mismo segundo
            # produzcan un criterio ambiguo.
            ids_de_prueba = [
                fila[0]
                for fila in conexion.execute(
                    text(
                        "SELECT id FROM interacciones "
                        "ORDER BY fecha ASC, id ASC LIMIT :limite"
                    ),
                    {"limite": FILAS_DE_PRUEBA},
                )
            ]

            if len(ids_de_prueba) < FILAS_DE_PRUEBA:
                print(
                    f"AVISO: la base tiene {total} filas y no hay "
                    f"{FILAS_DE_PRUEBA} para separar. No se borra nada."
                )
                return 1

            ultimo_de_prueba = max(ids_de_prueba)
            a_borrar = conexion.execute(
                text("SELECT COUNT(*) FROM interacciones WHERE id > :ultimo"),
                {"ultimo": ultimo_de_prueba},
            ).scalar() or 0

            print(f"Base            : {url.rsplit('/', 1)[-1]}")
            print(f"Filas totales   : {total}")
            print(f"Filas de prueba : {FILAS_DE_PRUEBA} "
                  f"(ids {min(ids_de_prueba)}-{ultimo_de_prueba})")
            print(f"A borrar        : {a_borrar}")

            if argumentos.simular:
                print("\nSIMULACION: no se borro nada.")
                return 0

            if a_borrar == 0:
                print("\nNo hay filas de demo que borrar.")
                return 0

            conexion.execute(
                text("DELETE FROM interacciones WHERE id > :ultimo"),
                {"ultimo": ultimo_de_prueba},
            )

        with motor.connect() as conexion:
            restante = conexion.execute(
                text("SELECT COUNT(*) FROM interacciones")
            ).scalar() or 0
        print(f"\n[OK] Borradas {a_borrar}. Quedan {restante} filas.")
        if restante != FILAS_DE_PRUEBA:
            print(
                f"AVISO: quedaron {restante} y se esperaban {FILAS_DE_PRUEBA}. "
                "Revisa el log."
            )
            return 1
        return 0
    finally:
        motor.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
