"""Pruebas de la base de conocimiento: corpus, fragmentacion y busqueda.

Estas pruebas cubren la Unidad III: la base de conocimiento (documentos),
su fragmentacion, la representacion vectorial y la busqueda semantica.
No necesitan el modelo de embeddings: usan vectores deterministas para
verificar la mecanica. La calidad real del modelo se comprueba con
`scripts/evaluar_busqueda.py`.

Ejecutar: python -m unittest -v test_conocimiento.py
"""

import unittest

import numpy as np

from conocimiento.nucleo import (
    Corpus,
    Fragmento,
    busqueda_tfidf,
    buscar,
    fragmentar,
    similitud_coseno,
    vectorizar,
)


def _fragmento(id_, texto, documento_id="DOC-1", area="Matematica"):
    return Fragmento(
        id=id_,
        documento_id=documento_id,
        titulo="Titulo",
        area=area,
        grado="5to grado",
        tema="tema",
        fuente="prueba",
        texto=texto,
    )


class Fragmentacion(unittest.TestCase):
    def test_01_un_texto_largo_se_divide(self):
        """Un documento largo se corta en varios fragmentos recuperables."""
        # Cada frase tiene 8 palabras; 30 frases son 240 palabras: por encima
        # del tope de 120 palabras, tiene que partirse.
        texto = " ".join(["Frase de prueba con palabras."] * 30)
        partes = fragmentar(texto)
        self.assertGreater(len(partes), 1)

    def test_02_los_fragmentos_no_son_vacios(self):
        partes = fragmentar(
            "Esta es una frase suficientemente larga para contar. "
            "Y esta segunda frase tambien tiene palabras de sobra."
        )
        self.assertTrue(partes)
        for parte in partes:
            self.assertTrue(parte.strip())

    def test_03_un_texto_corto_no_produce_fragmentos_inservibles(self):
        # Menos de 15 palabras no sirve para recuperar.
        self.assertEqual(fragmentar("Corto."), [])

    def test_04_los_parrafos_se_conservan_en_orden(self):
        texto = (
            "Primer parrafo con suficientes palabras para ser un fragmento util. "
            "Segundo parrafo que tambien tiene palabras suficientes para contar."
        )
        partes = fragmentar(texto)
        self.assertEqual(len(partes), 1)
        self.assertIn("Primer", partes[0])
        self.assertIn("Segundo", partes[0])

    def test_05_ningun_fragmento_supera_el_tope_de_palabras(self):
        """Cada fragmento cabe en la ventana que se manda al modelo."""
        texto = " ".join(["Oracion de longitud media para medir el corte."] * 40)
        for parte in fragmentar(texto):
            self.assertLessEqual(len(parte.split()), 120)

    def test_06_la_fragmentacion_es_determinista(self):
        """Dos llamadas con el mismo texto dan el mismo resultado."""
        texto = " ".join(["Frase repetida para la prueba de determinismo."] * 20)
        self.assertEqual(fragmentar(texto), fragmentar(texto))


class CorpusReal(unittest.TestCase):
    def test_01_el_corpus_de_prueba_se_carga(self):
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        self.assertGreaterEqual(len(corpus.documentos), 10)
        self.assertGreaterEqual(len(corpus.fragmentos), 10)

    def test_02_cada_documento_tiene_sus_areas_y_grados(self):
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        for documento in corpus.documentos:
            self.assertTrue(documento.get("area"))
            self.assertTrue(documento.get("grado"))
            self.assertTrue(documento.get("contenido"))

    def test_06_el_corpus_no_tiene_texto_corrupto(self):
        """El corpus es material de apoyo del docente: tiene que ser legible.

        Al redactarlo se colaron fragmentos en otros idiomas y palabras en
        ingles. Este test fija que el corpus no vuelve a ensuciarse.
        """
        import re

        from conocimiento.nucleo import cargar_corpus

        no_latino = re.compile(r"[\u1100-\u11ff\u3040-\u30ff\u3130-\u318f"
                               r"\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7af]")
        ingles = ("conditioning", "Typically", "Whenever", "participated",
                  "movement", "sailor")

        corpus = cargar_corpus()
        for documento in corpus.documentos:
            for campo in ("titulo", "tema", "contenido"):
                valor = documento.get(campo, "")
                self.assertIsNone(
                    no_latino.search(valor),
                    f"{documento['id']}.{campo} tiene caracteres no latinos",
                )
                for palabra in ingles:
                    self.assertNotIn(
                        palabra, valor,
                        f"{documento['id']}.{campo} tiene '{palabra}' en ingles",
                    )

    def test_07_el_corpus_avisa_que_es_material_de_prueba(self):
        """El corpus debe declarar que su contenido es de demostracion."""
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        self.assertTrue(corpus.aviso)
        self.assertIn("PRUEBA", corpus.aviso.upper())

    def test_03_el_inventario_cuenta_los_fragmentos(self):
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        inventario = corpus.inventario()
        self.assertEqual(len(inventario), len(corpus.documentos))
        total = sum(fila["fragmentos"] for fila in inventario)
        self.assertEqual(total, len(corpus.fragmentos))

    def test_04_los_fragmentos_heredan_los_datos_del_documento(self):
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        for fragmento in corpus.fragmentos:
            self.assertTrue(fragmento.area)
            self.assertTrue(fragmento.grado)
            # La cita lleva el id del documento entre corchetes:
            # [DOC-MAT-002.3]
            self.assertIn(fragmento.documento_id, fragmento.referencia)

    def test_05_el_id_la_posicion_y_la_cita_coinciden(self):
        """El id del fragmento, su posicion y la cita deben decir lo mismo.

        Si la posicion fuera 0-based, el id ("DOC-X.1") y la cita
        ("[DOC-X.1]") apuntarian a fragmentos distintos: el docente veria
        una referencia que no lleva al texto que le estan mostrando.
        """
        from conocimiento.nucleo import cargar_corpus

        corpus = cargar_corpus()
        for fragmento in corpus.fragmentos:
            self.assertEqual(fragmento.id, f"{fragmento.documento_id}.{fragmento.posicion}")
            self.assertEqual(fragmento.referencia, f"[{fragmento.documento_id}.{fragmento.posicion}]")
            # La posicion es 1-based: no existe un fragmento "0".
            self.assertGreaterEqual(fragmento.posicion, 1)


class BusquedaVectorial(unittest.TestCase):
    """La mecanica de la busqueda, con vectores deterministas."""

    def setUp(self):
        self.corpus = Corpus(
            nombre="prueba",
            documentos=[],
            fragmentos=[
                _fragmento("F1", "las fracciones y los numeros decimales", "DOC-MAT"),
                _fragmento("F2", "el ciclo del agua en la quebrada", "DOC-CIE", "Ciencia"),
                _fragmento("F3", "la lectura en voz alta en el aula", "DOC-COM", "Comunicacion"),
            ],
        )
        # Tres vectores en 2 dimensiones, normalizados.
        self.vectores = np.array(
            [
                [1.0, 0.0],  # F1
                [0.0, 1.0],  # F2
                [0.7, 0.7],  # F3
            ],
            dtype=np.float32,
        )

    def test_01_la_similitud_coseno_es_el_producto_escalar(self):
        consulta = np.array([1.0, 0.0], dtype=np.float32)
        puntajes = similitud_coseno(consulta, self.vectores)
        self.assertAlmostEqual(float(puntajes[0]), 1.0, places=5)
        self.assertAlmostEqual(float(puntajes[1]), 0.0, places=5)

    def test_02_la_busqueda_devuelve_el_fragmento_mas_proximo(self):
        resultados = buscar(
            "fracciones", self.corpus, self.vectores, limite=1,
            vector_consulta=np.array([1.0, 0.0], dtype=np.float32),
        )
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0].fragmento.id, "F1")

    def test_03_la_busqueda_puede_filtrar_por_area(self):
        resultados = buscar(
            "agua", self.corpus, self.vectores, limite=3, area="Ciencia",
            vector_consulta=np.array([0.0, 1.0], dtype=np.float32),
        )
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0].fragmento.area, "Ciencia")

    def test_04_la_busqueda_no_repite_documento(self):
        """Dos fragments del mismo documento no ocupan los dos primeros lugares."""
        corpus = Corpus(
            nombre="prueba",
            documentos=[],
            fragmentos=[
                _fragmento("A1", "tema uno del documento", "DOC-X"),
                _fragmento("A2", "tema dos del mismo documento", "DOC-X"),
                _fragmento("B1", "otro documento distinto", "DOC-Y"),
            ],
        )
        vectores = np.array(
            [[1.0, 0.0], [0.99, 0.1], [0.0, 1.0]], dtype=np.float32
        )
        resultados = buscar(
            "tema", corpus, vectores, limite=2,
            vector_consulta=np.array([1.0, 0.0], dtype=np.float32),
        )
        documentos = [r.fragmento.documento_id for r in resultados]
        self.assertEqual(len(documentos), len(set(documentos)))

    def test_05_los_resultados_ordenan_de_mayor_a_menor(self):
        resultados = buscar(
            "agua", self.corpus, self.vectores, limite=3,
            vector_consulta=np.array([0.0, 1.0], dtype=np.float32),
        )
        puntajes = [r.puntaje for r in resultados]
        self.assertEqual(puntajes, sorted(puntajes, reverse=True))

    def test_06_los_vectores_se_normalizan(self):
        vectores = vectorizar(["hola", "adios", "otra frase distinta"])
        for vector in vectores:
            self.assertAlmostEqual(float(np.linalg.norm(vector)), 1.0, places=4)


class LineaBaseTfidf(unittest.TestCase):
    def test_01_la_busqueda_tfidf_encuentra_palabras_literales(self):
        corpus = Corpus(
            nombre="prueba",
            documentos=[],
            fragmentos=[
                _fragmento("F1", "las fracciones del marketplace", "DOC-MAT"),
                _fragmento("F2", "el ciclo del agua en la quebrada", "DOC-CIE", "Ciencia"),
            ],
        )
        resultados = busqueda_tfidf("fracciones", corpus, limite=1)
        self.assertEqual(resultados[0].fragmento.id, "F1")

    def test_02_tfidf_no_encuentra_sin_palabras_compartidas(self):
        """La limitacion de TF-IDF: solo ve palabras literales."""
        corpus = Corpus(
            nombre="prueba",
            documentos=[],
            fragmentos=[
                _fragmento("F1", "cuanto cuesta el kilogramo de papa", "DOC-MAT"),
                _fragmento("F2", "el agua de la quebrada baja por el pueblo", "DOC-CIE", "Ciencia"),
            ],
        )
        resultados = busqueda_tfidf("precio", corpus, limite=2)
        # "precio" no esta en ningun fragmento: TF-IDF no puede inferirlo.
        self.assertEqual(resultados[0].puntaje, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
