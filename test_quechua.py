"""Corte vertical 1: el robot responde en quechua con MiniMax, sin Groq.

Que se verifica:
1. `pensar()` usa MiniMax cuando no hay clave de Groq (o cuando se fuerza
   el proveedor). Antes solo hablab a Groq: sin esa clave el robot no
   respondia nada.
2. La deteccion de quechua detecta el quechua REAL (no solo "quiero que
   hables quechua"): la columna `idioma` guardaba intencion, no idioma.

El cambio es deliberadamente ligero: no se rediseña el agente ni se toca
el contrato HTTP con el ESP32. Solo se abre un camino que hoy esta cerrado.
"""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


class TestProveedorDeTextoDelRobot(unittest.TestCase):
    """El robot (server.pensar) debe poder usar MiniMax, no solo Groq."""

    def setUp(self):
        import server

        self.server = server

    def test_el_robot_tiene_una_lista_de_modelos_por_proveedor(self):
        """Debe existir la lista de modelos segun el proveedor configurado."""
        self.assertTrue(
            hasattr(self.server, "MODELOS_POR_PROVEEDOR"),
            "falta MODELOS_POR_PROVEEDOR en server.py",
        )
        self.assertIn("groq", self.server.MODELOS_POR_PROVEEDOR)
        self.assertIn("minimax", self.server.MODELOS_POR_PROVEEDOR)

    def test_sin_clave_de_groq_el_robot_usa_minimax(self):
        """Sin clave de Groq, `pensar` debe caer a MiniMax."""
        claves = {
            "groq": "",
            "minimax": "clave-de-prueba",
        }
        modelo = self.server.modelo_texto_disponible(claves)
        self.assertEqual(modelo, "minimax")

    def test_con_clave_de_groq_el_robot_usa_groq(self):
        """Groq tiene prioridad: es el proveedor por defecto."""
        claves = {"groq": "clave-de-prueba", "minimax": "clave-de-prueba"}
        self.assertEqual(self.server.modelo_texto_disponible(claves), "groq")

    def test_sin_ninguna_clave_no_hay_modelo(self):
        """Sin ninguna clave no hay modelo: el error debe ser explicito."""
        claves = {"groq": "", "minimax": ""}
        self.assertIsNone(self.server.modelo_texto_disponible(claves))


class TestDeteccionDeQuechuaReal(unittest.TestCase):
    """La deteccion debe ver quechua, no solo la peticion de hablarlo."""

    def setUp(self):
        from robot import cerebro

        self.cerebro = cerebro

    def test_detecta_quechua_real(self):
        """Frases en quechua se detectan como quechua."""
        for frase in (
            "Imayna mikhuyanqui",
            "Haynata llaqtanchik",
            "Puka wasi rikuni",
            "Imayna yachayta sinqiranchik",
        ):
            self.assertEqual(
                self.cerebro.detectar_idioma(frase),
                "Quechua",
                f"no detecto quechua en {frase!r}",
            )

    def test_español_no_es_quechua(self):
        """El español corriente no debe clasificarse como quechua."""
        for frase in (
            "que hora es",
            "cuantos hermanos tienes",
            "quiero ver una casa roja",
        ):
            self.assertEqual(
                self.cerebro.detectar_idioma(frase),
                "Español",
                f"clasifico como quechua {frase!r}",
            )

    def test_la_peticion_de_quechua_sigue_siendo_quechua(self):
        """El comportamiento anterior no debe romperse."""
        self.assertEqual(
            self.cerebro.detectar_idioma("quiero que hables quechua"),
            "Quechua solicitado",
        )


class TestParserDeLaRespuesta(unittest.TestCase):
    """El razonamiento del modelo NUNCA debe llegar al altavoz.

    MiniMax mete su razonamiento en `content`, entre `<think>` y el cierre.
    El cierre no siempre es `</think>`: a veces viene como `</mm:think>`
    (con un caracter de ancho cero). Cuando el parser no lo reconoce, el
    razonamiento en ingles pasa al TTS y el nino oye "Let's answer...".
    Medido hoy: 827 KB de audio por leer el razonamiento.
    """

    def setUp(self):
        import server

        self.server = server

    def test_quita_el_razonamiento_con_el_cierre_normal(self):
        self.assertEqual(
            self.server._texto_de_respuesta(
                "<think>\nWe need translate.</think>\nClaro, te mostrare una casa roja."
            ),
            "Claro, te mostrare una casa roja.",
        )

    def test_quita_el_razonamiento_con_el_cierre_de_minimax(self):
        """El cierre raro de MiniMax: `</mm:think>`."""
        contenido = (
            "<think>\nWe need translate. Quechua means see a red house."
            "</mm:think>"
            "Claro, te mostrare una casa roja."
        )
        texto = self.server._texto_de_respuesta(contenido)
        self.assertEqual(texto, "Claro, te mostrare una casa roja.")
        self.assertNotIn("translate", texto)
        self.assertNotIn("<think>", texto)

    def test_sin_razonamiento_devuelve_el_texto(self):
        self.assertEqual(
            self.server._texto_de_respuesta("Hola, soy Yachaybot."),
            "Hola, soy Yachaybot.",
        )

    def test_usa_el_razonamiento_si_no_hay_contenido(self):
        self.assertEqual(
            self.server._texto_de_respuesta(None, "Hola, soy Yachaybot."),
            "Hola, soy Yachaybot.",
        )


if __name__ == "__main__":
    unittest.main()
