"""Pruebas de la base de conocimiento en el panel docente.

El docente tiene que poder revisar el corpus y probar la busqueda
semantica desde la interfaz. Estas pruebas comprueban el servicio que
sustenta esa pantalla y las rutas que la exponen.

Ejecutar: python -m unittest -v test_conocimiento_panel.py
"""

import os
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from almacen.esquema import Base, crear_todo
from web.panel import crear_panel

BD_PRUEBAS = os.environ.get(
    "YACHAYBOT_DB_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
)


class ServicioDeConocimiento(unittest.TestCase):
    """El servicio que lee el corpus y hace las busquedas."""

    def test_01_el_corpus_se_carga(self):
        from conocimiento import servicio

        corpus = servicio.corpus()
        self.assertGreaterEqual(len(corpus.documentos), 10)

    def test_02_el_inventario_tiene_un_documento_por_documento(self):
        from conocimiento import servicio

        inventario = servicio.inventario()
        self.assertEqual(len(inventario), len(servicio.corpus().documentos))
        for fila in inventario:
            self.assertTrue(fila["id"])
            self.assertTrue(fila["titulo"])
            self.assertGreaterEqual(fila["fragmentos"], 1)

    def test_03_el_estado_reporta_los_embeddings(self):
        from conocimiento import servicio

        estado = servicio.estado()
        self.assertTrue(estado["embeddings"])
        self.assertGreater(estado["dimensiones"], 0)
        self.assertEqual(estado["documentos"], len(servicio.corpus().documentos))

    def test_04_una_consulta_vacia_no_devuelve_nada(self):
        from conocimiento import servicio

        self.assertEqual(servicio.buscar_documentos(""), [])
        self.assertEqual(servicio.buscar_documentos("   "), [])

    def test_05_la_busqueda_semantica_encuentra_el_tema(self):
        """La pregunta no comparte palabras con el documento, y lo encuentra."""
        from conocimiento import servicio

        resultados = servicio.buscar_documentos(
            "cuanto cuesta el kilogramo de papa en el mercado", limite=3
        )
        self.assertTrue(resultados)
        # El primer resultado debe ser el documento de fracciones.
        self.assertIn("fraccion", resultados[0]["tema"].lower() + resultados[0]["titulo"].lower())

    def test_06_la_busqueda_devuelve_la_forma_del_panel(self):
        from conocimiento import servicio

        resultado = servicio.buscar_documentos("agua de la quebrada", limite=1)[0]
        for campo in ("id", "documento_id", "titulo", "area", "grado", "tema",
                      "texto", "referencia", "puntaje"):
            self.assertIn(campo, resultado)
        self.assertTrue(resultado["referencia"].startswith("["))

    def test_07_la_busqueda_puede_filtrar_por_area(self):
        from conocimiento import servicio

        resultados = servicio.buscar_documentos(
            "agua", limite=5, area="Matematica"
        )
        for resultado in resultados:
            self.assertEqual(resultado["area"], "Matematica")

    def test_08_la_linea_base_tfidf_esta_disponible(self):
        """La comparacion con palabras literales es parte de la defensa."""
        from conocimiento import servicio

        resultados = servicio.buscar_documentos(
            "fracciones", limite=3, usar_tfidf=True
        )
        self.assertTrue(resultados)

    def test_09_sin_embeddings_devuelve_vacio_y_no_falla(self):
        """Sin vectores la busqueda semantica no puede funcionar."""
        from conocimiento import servicio

        with patch.object(servicio, "vectores", return_value=None):
            self.assertEqual(servicio.buscar_documentos("agua"), [])


class RutasDelConocimiento(unittest.TestCase):
    """Las rutas que el panel expone para revisar la base de conocimiento."""

    @classmethod
    def setUpClass(cls):
        cls.motor = create_engine(BD_PRUEBAS, future=True)
        Base.metadata.drop_all(cls.motor)
        crear_todo(cls.motor)

        cls.env = patch.dict(os.environ, {"YACHAYBOT_DB_URL": BD_PRUEBAS})
        cls.env.start()

        cls.app = crear_panel()
        cls.app.testing = True
        cls.cliente = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        Base.metadata.drop_all(cls.motor)
        cls.motor.dispose()

    def test_01_la_pagina_de_conocimiento_responde_200(self):
        respuesta = self.cliente.get("/conocimiento")
        self.assertEqual(respuesta.status_code, 200)

    def test_02_la_pagina_muestra_el_corpus(self):
        html = self.cliente.get("/conocimiento").get_data(as_text=True)
        self.assertIn("Base de conocimiento", html)
        # El aviso de material de prueba debe verse: el docente tiene que
        # saber que el contenido no es material oficial.
        self.assertIn("PRUEBA", html.upper())

    def test_03_el_inventario_aparece_en_la_pagina(self):
        html = self.cliente.get("/conocimiento").get_data(as_text=True)
        self.assertIn("DOC-MAT-002", html)

    def test_04_la_api_de_busqueda_devuelve_fragmentos(self):
        respuesta = self.cliente.get("/api/conocimiento/buscar?q=agua+de+la+quebrada")
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json
        self.assertTrue(datos["resultados"])
        self.assertIn("referencia", datos["resultados"][0])

    def test_05_la_api_devuelve_los_datos_del_corpus(self):
        respuesta = self.cliente.get("/api/conocimiento")
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json
        self.assertGreaterEqual(datos["documentos"], 10)
        self.assertTrue(datos["embeddings"])

    def test_06_la_busqueda_sin_consulta_no_devuelve_500(self):
        respuesta = self.cliente.get("/api/conocimiento/buscar?q=")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json["resultados"], [])

    def test_07_el_panel_enlaza_con_la_base_de_conocimiento(self):
        html = self.cliente.get("/dashboard?dias=0").get_data(as_text=True)
        self.assertIn("/conocimiento", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
