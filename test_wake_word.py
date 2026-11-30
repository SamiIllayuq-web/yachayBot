"""Pruebas del wake word contra transcripciones REALES de Whisper.

Origen de los casos: log del monitor del ESP32 del 16-11-2026
(`registros/monitor_2026-11-16.log`). En 81 episodios de grabacion hubo 71
"frase ignorada" y solo 5 detecciones correctas. El microfono SI oia voz
(el pico de amplitud de las ignoradas fue de 1350 en mediana), asi que el
fallo estaba en el filtro del nombre, no en el microfono.

Whisper no transcribe "Yachaybot" de forma estable en audio real con ruido de
sala: produce "yachaypot", "yachaybot" partido, "yachaibot", "yachai", etc.
Este archivo fija ese comportamiento para que no vuelva a romperse.
"""

import unittest

from robot.cerebro import (
    contiene_wake_word,
    extraer_pregunta_con_wake,
    normalizar_texto,
)


class TestWakeWordVariantes(unittest.TestCase):
    """Variantes exactas que ya se aceptaban (no deben romperse)."""

    def test_variantes_exactas(self):
        for frase in (
            "Yachaybot, que hora es",
            "yachaybot hola",
            "yachaibot hola",
            "yachay bot que dia es",
            "yachai bot responde",
            "yachay pod que hora es",
        ):
            with self.subTest(frase=frase):
                self.assertTrue(contiene_wake_word(frase))

    def test_no_esfrase_larga(self):
        self.assertFalse(contiene_wake_word("esta es una frase larga " * 5))

    def test_texto_vacio(self):
        self.assertFalse(contiene_wake_word(""))
        self.assertFalse(contiene_wake_word("   "))


class TestWakeWordConElAsrDeMiniMax(unittest.TestCase):
    """Lo que el ASR de MiniMax produce de verdad.

    Sin clave de Groq el oido del robot es `asr-1.0` de MiniMax, que NO
    transcribe "Yachaybot" como "Yachaybot": lo parte en "Ya che vot".
    Medido hoy con el audio real. El filtro debia aceptarlo, porque si no
    /wake responde "0" y el robot no despierta.
    """

    def test_acepta_la_forma_que_de_verdad_produce_minimax(self):
        for frase in (
            "Ya che vot qué hora es",
            "Ya, che vot qué hora es?",
            "ya che vot que dia es hoy",
        ):
            with self.subTest(frase=frase):
                self.assertTrue(
                    contiene_wake_word(frase),
                    f"no reconocio el nombre del ASR de MiniMax en: {frase!r}",
                )

    def test_extrae_la_pregunta_de_esa_forma(self):
        self.assertEqual(
            extraer_pregunta_con_wake("Ya che vot qué hora es"),
            "que hora es",
        )


class TestWakeWordTranscripcionesReales(unittest.TestCase):
    """Casos que fallaron en el arranque real y ahora deben aceptarse."""

    def test_variantes_foneticas(self):
        for frase in (
            "yachaypot",           # 'b' transcrito como 'p'
            "yachaibot",           # swap de vocal
            "yachay bot",          # partido con espacio
            "yachai",              # primera silaba + 'i' final
            "yachay",              # nombre sin 'bot'
            "yachai por favor",    # con palabra vacía
            "yachaybot por favor que hora es",
            "yachaibot que dia es hoy",
            "ya chai bot",         # con espacio dentro
            "yachay pots",         # ruido añadido al final
            "yachaibot porfavor dime la hora",
            "yachayvot",           # 'b' como 'v'
            "yachay bot dime que hora es",
            "yachaby bot",         # 'y' como 'i'
        ):
            with self.subTest(frase=frase):
                self.assertTrue(
                    contiene_wake_word(frase),
                    f"no reconocio el nombre en: {frase!r}",
                )

    def test_nombre_corto_necesita_bot(self):
        """"yacha" solo es demasiado ambiguo: en el log salia como 'yacha de que'.

        El nombre se acepta si llega con 'bot' al lado o si tiene la forma
        larga ('yachay', 'yachai', 'yachaypot')."""
        self.assertFalse(contiene_wake_word("yacha"))
        self.assertTrue(contiene_wake_word("yacha bot"))
        self.assertTrue(contiene_wake_word("yacha bot que hora es"))

    def test_no_confunde_ruido_con_el_nombre(self):
        """Palabras que empiezan igual pero NO son el nombre."""
        for frase in (
            "yacha de que",          # "yacha" como parte de otra frase
            "hola",                  # ruido de sala
            "el robot se callo",
            "estoy hablando con mi amigo",
            "jaja que risa",
            "y ahora que",
            "muchacho",              # empieza por 'mu'
            "yambe que tal",
        ):
            with self.subTest(frase=frase):
                self.assertFalse(
                    contiene_wake_word(frase),
                    f"acepto ruido como si fuera el nombre: {frase!r}",
                )


class TestPreguntaConWake(unittest.TestCase):
    def test_extrae_pregunta(self):
        self.assertEqual(
            extraer_pregunta_con_wake("Yachaybot que hora es"),
            "que hora es",
        )

    def test_extrae_pregunta_con_variante_fonetica(self):
        self.assertEqual(
            extraer_pregunta_con_wake("yachaypot que hora es"),
            "que hora es",
        )

    def test_solo_saludo_no_es_pregunta(self):
        self.assertEqual(extraer_pregunta_con_wake("Yachaybot hola"), "")

    def test_solo_saludo_con_variante_fonetica(self):
        self.assertEqual(extraer_pregunta_con_wake("yachaypot hola"), "")

    def test_palabras_vacias_se_filtran(self):
        self.assertEqual(
            extraer_pregunta_con_wake("yachaybot oye por favor que hora es"),
            "oye por favor que hora es",
        )


class TestNormalizacion(unittest.TestCase):
    def test_quita_tildes_y_puntuacion(self):
        self.assertEqual(
            normalizar_texto("¿Qué hora es?"),
            "que hora es",
        )


if __name__ == "__main__":
    unittest.main()
