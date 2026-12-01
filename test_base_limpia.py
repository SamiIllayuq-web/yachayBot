"""Pruebas de la base limpia: 25 filas de prueba (R2).

La base de la v1 tenia 64 filas y el 72 % caia en "Otros" (46 de 64): el
clasificador no entendia quechua y el panel no servia para analitica. R2
borra y recrea la base, y la deja con 25 filas que si sirvan:

- 20 en quechua chanka de Huancavelica, redactadas con el vocabulario del
  corpus oficial del MINEDU.
- 5 en espanol, de tema escolar de primaria.

Reglas que se fijan aqui:

1. 25 filas en total: 20 con `idioma == "Quechua"` y 5 con
   `idioma == "Espanol"`.
2. Ninguna fila quechua cae en `tema == "Otros"`: para eso esta el
   vocabulario quechua del clasificador (commit bc8d548).
3. El `tema` sale de `clasificar_tema()` REAL, no escrito a mano: el campo
   que el sistema calcula se calcula con el sistema.
4. La `respuesta` corresponde al tema de su fila.
5. Fechas en el pasado, con la mas reciente de hoy o ayer: el filtro por
   defecto del panel son 30 dias.

Este archivo NO escribe en la base de produccion: usa `yachaybot_test`.
"""

import os
import unittest
from datetime import datetime
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from robot.cerebro import clasificar_tema, detectar_idioma
from scripts.generar_datos_prueba import (
    PREGUNTAS_QUECHUA,
    RESPUESTAS,
    generar_registros_base_limpia,
)

BD_PRUEBAS = os.environ.get(
    "YACHAYBOT_DB_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
)


class TestBaseLimpia(unittest.TestCase):
    """25 filas coherentes, 20 en quechua y 5 en espanol."""

    @classmethod
    def setUpClass(cls):
        cls.registros = generar_registros_base_limpia()

    def test_01_son_25_filas(self):
        self.assertEqual(len(self.registros), 25)

    def test_02_20_quechua_y_5_espanol(self):
        quechua = [r for r in self.registros if r["idioma"] == "Quechua"]
        espanol = [r for r in self.registros if r["idioma"] == "Español"]
        self.assertEqual(len(quechua), 20, "faltan filas en quechua")
        self.assertEqual(len(espanol), 5, "faltan filas en espanol")

    def test_03_ninguna_fila_quechua_cae_en_otros(self):
        """Sin esto, la base "limpia" seguiria sin servir para analitica."""
        otros = [
            r["pregunta"]
            for r in self.registros
            if r["idioma"] == "Quechua" and r["tema"] == "Otros"
        ]
        self.assertEqual(otros, [], f"filas quechua en 'Otros': {otros}")

    def test_04_el_tema_es_el_que_calcula_el_robot(self):
        """El tema no se escribe a mano: sale del clasificador real."""
        for registro in self.registros:
            with self.subTest(pregunta=registro["pregunta"]):
                self.assertEqual(
                    registro["tema"], clasificar_tema(registro["pregunta"])
                )

    def test_05_el_idioma_es_el_detectado(self):
        for registro in self.registros:
            with self.subTest(pregunta=registro["pregunta"]):
                self.assertEqual(
                    registro["idioma"], detectar_idioma(registro["pregunta"])
                )

    def test_06_la_respuesta_corresponde_al_tema(self):
        for registro in self.registros:
            with self.subTest(pregunta=registro["pregunta"]):
                self.assertEqual(registro["respuesta"], RESPUESTAS[registro["tema"]])

    def test_07_las_fechas_estan_en_pasado(self):
        ahora = datetime.now()
        for registro in self.registros:
            fecha = datetime.fromisoformat(registro["fecha"])
            with self.subTest(pregunta=registro["pregunta"]):
                self.assertLessEqual(fecha, ahora)

    def test_08_la_mas_reciente_es_de_hoy_o_ayer(self):
        """El filtro por defecto del panel son 30 dias: si no, sale vacio."""
        ahora = datetime.now()
        fechas = [datetime.fromisoformat(r["fecha"]) for r in self.registros]
        self.assertLessEqual((ahora - max(fechas)).days, 1)

    def test_09_no_hay_preguntas_repetidas(self):
        preguntas = [r["pregunta"] for r in self.registros]
        self.assertEqual(len(preguntas), len(set(preguntas)))

    def test_10_los_tiempos_cuadran(self):
        for registro in self.registros:
            suma = (
                registro["ms_stt"] + registro["ms_respuesta"] + registro["ms_tts"]
            )
            with self.subTest(pregunta=registro["pregunta"]):
                self.assertEqual(registro["ms_total"], suma)

    def test_11_las_20_preguntas_quechua_estan_redactadas(self):
        """Las 20 quechua salen de la lista del proyecto, no improvisadas."""
        self.assertEqual(len(PREGUNTAS_QUECHUA), 20)
        en_registros = {
            r["pregunta"] for r in self.registros if r["idioma"] == "Quechua"
        }
        self.assertEqual(en_registros, set(PREGUNTAS_QUECHUA))


class TestBaseLimpiaEnPostgres(unittest.TestCase):
    """La base de pruebas queda con las 25 filas y el esquema correcto."""

    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(
            os.environ,
            {
                "YACHAYBOT_DB_URL": BD_PRUEBAS,
                "YACHAYBOT_DB_RO_URL": BD_PRUEBAS,
            },
        )
        cls.env.start()
        from almacen.esquema import Base, crear_todo
        from almacen.repositorio import RepositorioInteracciones
        from almacen.sesiones import sesion_datos
        from sqlalchemy import delete
        from almacen.esquema import Interaccion

        motor = create_engine(BD_PRUEBAS, future=True)
        Base.metadata.drop_all(motor)
        crear_todo(motor)
        motor.dispose()

        with sesion_datos() as sesion:
            sesion.execute(delete(Interaccion))
            repositorio = RepositorioInteracciones(sesion)
            for registro in generar_registros_base_limpia():
                repositorio.registrar(registro)
            sesion.commit()

        cls.motor = create_engine(BD_PRUEBAS, future=True)
        cls.Sesion = sessionmaker(bind=cls.motor, future=True)

    @classmethod
    def tearDownClass(cls):
        from almacen.esquema import Base

        Base.metadata.drop_all(cls.motor)
        cls.motor.dispose()
        cls.env.stop()

    def test_01_la_tabla_tiene_25_filas(self):
        sesion = self.Sesion()
        try:
            total = sesion.execute(
                text("select count(*) from interacciones")
            ).scalar()
        finally:
            sesion.close()
        self.assertEqual(total, 25)

    def test_02_el_conteo_por_tema_no_tiene_otros(self):
        sesion = self.Sesion()
        try:
            otros = sesion.execute(
                text("select count(*) from interacciones where tema = 'Otros'")
            ).scalar()
        finally:
            sesion.close()
        self.assertEqual(otros, 0, "hay filas en 'Otros': la base no sirve")

    def test_03_el_conteo_por_idioma(self):
        sesion = self.Sesion()
        try:
            filas = sesion.execute(
                text(
                    "select idioma, count(*) from interacciones group by 1 order by 1"
                )
            ).all()
        finally:
            sesion.close()
        conteo = {f[0]: f[1] for f in filas}
        self.assertEqual(conteo.get("Quechua"), 20)
        self.assertEqual(conteo.get("Español"), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
