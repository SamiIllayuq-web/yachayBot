"""Pruebas de los datos de prueba de interacciones.

Los datos de prueba existen para que el docente vea el panel con contenido
y el agente pueda redactar borradores. Para que sirvan tienen que ser
coherentes: el tema de cada fila debe ser el que el robot le asigna a esa
pregunta, y la respuesta debe corresponder al tema.

Ejecutar: python -m unittest -v test_datos_prueba.py
"""

import unittest

from robot.cerebro import clasificar_tema, detectar_idioma
from scripts.generar_datos_prueba import PREGUNTAS, RESPUESTAS, generar_registros


class CoherenciaDeLasPreguntas(unittest.TestCase):
    """Cada pregunta debe caer en el area donde esta declarada."""

    def test_01_cada_pregunta_clasifica_en_su_area(self):
        """El area declarada tiene que ser la que devuelve el clasificador."""
        for area, preguntas in PREGUNTAS.items():
            for pregunta in preguntas:
                self.assertEqual(
                    clasificar_tema(pregunta), area,
                    f"'{pregunta}' deberia clasificar como {area}",
                )

    def test_02_no_hay_preguntas_repetidas(self):
        """Una pregunta repetida infla los conteos del panel sin sentido."""
        todas = [p for preguntas in PREGUNTAS.values() for p in preguntas]
        self.assertEqual(len(todas), len(set(todas)))

    def test_03_hay_preguntas_de_cada_area(self):
        """Un area sin preguntas deja el panel con un tema vacio."""
        for area in PREGUNTAS:
            self.assertGreaterEqual(len(PREGUNTAS[area]), 4, area)

    def test_04_todo_tema_tiene_respuesta(self):
        """Si un tema no tiene respuesta, la fila queda incoherente."""
        for area in PREGUNTAS:
            self.assertIn(area, RESPUESTAS, area)


class CoherenciaDeLosRegistros(unittest.TestCase):
    """Los registros generados tienen que ser coherentes entre si."""

    @classmethod
    def setUpClass(cls):
        cls.registros = generar_registros(45, 20261116)

    def test_01_se_generan_registros(self):
        self.assertGreater(len(self.registros), 50)

    def test_02_el_tema_es_el_que_calcula_el_robot(self):
        """El tema no se escribe a mano: sale del clasificador real."""
        for registro in self.registros:
            self.assertEqual(
                registro["tema"], clasificar_tema(registro["pregunta"]),
                registro["pregunta"],
            )

    def test_03_la_respuesta_corresponde_al_tema(self):
        """Una fila de matematicas no puede traer la respuesta de arte."""
        for registro in self.registros:
            if registro["estado"] != "Respondida":
                self.assertIsNone(registro["respuesta"])
            else:
                self.assertEqual(registro["respuesta"], RESPUESTAS[registro["tema"]])

    def test_04_las_fechas_estan_en_pasado_y_ordenadas(self):
        """Las fechas van del presente hacia atras, sin fechas futuras."""
        import datetime

        ahora = datetime.datetime.now()
        fechas = [
            datetime.datetime.fromisoformat(r["fecha"]) for r in self.registros
        ]
        for fecha in fechas:
            self.assertLessEqual(fecha, ahora)
        # El registro mas reciente es de hoy o de ayer, no de hace meses:
        # si no, el panel con el filtro de 30 dias seguiria salen vacio.
        self.assertLessEqual((ahora - max(fechas)).days, 1)

    def test_05_los_tiempos_son_coherentes_con_el_total(self):
        """El total es la suma de las etapas: si no, el promedio miente."""
        for registro in self.registros:
            suma = (
                registro["ms_stt"] + registro["ms_respuesta"] + registro["ms_tts"]
            )
            self.assertEqual(registro["ms_total"], suma)

    def test_06_el_estado_y_el_origen_cuadran(self):
        """Una fila respondida por el modelo no puede estar sin respuesta."""
        for registro in self.registros:
            if registro["estado"] == "Respondida":
                self.assertEqual(registro["origen_respuesta"], "llm")
            else:
                self.assertEqual(registro["origen_respuesta"], "local")

    def test_07_el_idioma_es_el_detectado(self):
        for registro in self.registros:
            self.assertEqual(registro["idioma"], detectar_idioma(registro["pregunta"]))

    def test_08_la_generacion_es_reproducible(self):
        """La misma semilla da los mismos datos: el panel es estable."""
        otra = generar_registros(45, 20261116)
        self.assertEqual(
            [r["pregunta"] for r in self.registros],
            [r["pregunta"] for r in otra],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
