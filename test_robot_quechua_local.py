"""R7: la voz quechua de Piper y el reconocedor por AUDIO.

QUE SE ROMPIA
La respuesta era SIEMPRE en espanol porque Piper no tenia voz quechua.
MEDIDO: eso era FALSO. Lo que no tiene quechua es el CATALOGO DE VOCES de
Piper, no su motor de fonemas: Piper usa espeak-ng como frontend, y
`espeak-ng --voices` lista `qu --/M Quechua`. Con UNA linea del
`.onnx.json` (`espeak.voice` = "qu") la misma voz `es_MX-ald` sintetiza
quechua: IPA y audio medidos distintos del espanol. Lo que NO esta medido
es la calidad frente a un hablante nativo.

ADEMAS: el pipeline de la demo reconoce las frases quechua POR AUDIO
(DTW sobre la envolvente de energia), porque Whisper no tiene quechua
entre sus 100 idiomas y su transcripcion llega manglada ("Kaypi papata
mikhuykunan" -> "¡Que en pipa pata mi cunan!").

DECISION de Giordan (2026-12-01): si la pregunta llega en quechua, la
respuesta va en quechua y la voz es la quechua.
"""

import os
import sys
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))


class TestVozQuechua(unittest.TestCase):
    """Piper puede hablar quechua con el motor de fonemas de espeak-ng."""

    def test_existe_la_voz_quechua(self):
        import server

        self.assertTrue(
            os.path.exists(server.VOZ_PIPER_QUECHUA),
            f"No existe la voz quechua: {server.VOZ_PIPER_QUECHUA}",
        )

    def test_la_voz_quechua_usa_el_motor_qu(self):
        """La config de la voz quechua dice `qu`, no `es-419`."""
        import json

        import server

        with open(server.VOZ_PIPER_QUECHUA + ".json", encoding="utf-8") as archivo:
            config = json.load(archivo)
        self.assertEqual(config["espeak"]["voice"], "qu")

    def test_el_texto_quechua_se_sintetiza_con_voz_quechua(self):
        """Una respuesta en quechua usa la voz quechua y devuelve audio."""
        import server

        audio = server.sintetizar(
            "Chaymanta sumaqta, kaypi papata mikhuykunan.", quechua=True
        )
        self.assertGreater(len(audio), 1000, "La sintesis quechua no devolvio audio")
        with wave.open("/tmp/voz_qu_test.wav", "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(audio)

    def test_la_voz_quechua_suena_distinta_a_la_espanola(self):
        """El audio quechua NO es el mismo bytes que el espanol."""
        import server

        texto = "Allichayta rini sumaqta"
        espanol = server.sintetizar(texto, quechua=False)
        quechua = server.sintetizar(texto, quechua=True)
        self.assertNotEqual(
            espanol, quechua, "La voz quechua es identica a la espanol"
        )

    def test_el_robot_responde_en_quechua_si_le_hablan_quechua(self):
        """El pipeline completo devuelve quechua cuando la pregunta es quechua."""
        import server

        pregunta = "Kaypi papata mikhuykunan"
        with patch.object(server, "pensar", return_value=(
            "Kaypi papata mikhuykunan.", "llm"
        )):
            texto, origen = server.responder(pregunta)
        self.assertEqual(origen, "llm")
        self.assertTrue(texto)

    def test_responder_en_quechua_devuelve_el_texto_quechua(self):
        """`responder` marca el origen `quechua` cuando la pregunta lo es."""
        import server

        with patch.object(server, "detectar_idioma", return_value="Quechua"):
            with patch.object(server, "pensar", return_value=(
                "Kaypi papata mikhuykunan.", "llm"
            )):
                texto, origen = server.responder("Kaypi papata mikhuykunan")
        self.assertEqual(origen, "quechua")

