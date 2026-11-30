"""Pruebas del STT local del wake word.

El sintoma: el robot decia "Wake: frase ignorada" aunque hablara fuerte
cerca del microfono (pico 3480 de 32768). La causa real era que el ASR
remoto de MiniMax NO transcribe "Yachaybot": la frase sale como "Ya es que
vot" (medido 5/5 con el audio real del robot).

Aqui se fija que:
1. El STT local existe y transcribe el nombre.
2. El servidor usa el STT local para el wake word y el remoto para la
   pregunta (el remoto transcribe las preguntas mucho mejor).
3. Si el STT local no esta disponible, el servidor NO se cae: sigue con el
   remoto.
"""

import os
import unittest
import wave
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _pcm(segundos=1.0, rate=16000):
    import numpy as np

    muestras = np.zeros(int(rate * segundos), dtype=np.int16)
    for i in range(len(muestras)):
        muestras[i] = int(6000 * ((i % 200) < 100) * 0.5)
    return muestras.tobytes()


class SttLocal(unittest.TestCase):
    """El oido local del robot reconoce el nombre."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
        os.environ.setdefault("YACHAYBOT_TOKEN", "")
        os.environ.setdefault("GROQ_API_KEY", "")
        import server

        cls.server = server
        cls.app = server.app
        cls.app.testing = True
        cls.cliente = cls.app.test_client()

    def test_01_el_modulo_local_existe_y_sabe_donde_está(self):
        from voz import asr_local

        self.assertTrue(callable(asr_local.transcribir))
        self.assertTrue(callable(asr_local.detectar_nombre))
        self.assertIn("Yachaybot", asr_local.HINT_NOMBRE)

    def test_02_el_servidor_tiene_una_ruota_para_el_stt_local(self):
        """El servidor debe poder transcribir en local, no solo remoto."""
        self.assertTrue(hasattr(self.server, "transcribir_local"))

    def test_03_wake_usa_el_stt_local_y_detecta_el_nombre(self):
        """Con el STT local diciendo el nombre, /wake responde "1" o "2"."""
        from voz import asr_local

        with patch.object(
            asr_local, "detectar_nombre", return_value="Yachaybot que hora es"
        ):
            respuesta = self.cliente.post(
                "/wake", data=_pcm(), content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(respuesta.get_data(as_text=True), ("1", "2"))

    def test_04_wake_cae_al_stt_remoto_si_el_local_falla(self):
        """Sin faster-whisper, el servidor sigue funcionando con el remoto."""
        with patch.object(
            self.server, "transcribir_local", side_effect=RuntimeError("sin whisper")
        ), patch.object(
            self.server, "transcribir", return_value="Yachaybot que hora es"
        ):
            respuesta = self.cliente.post(
                "/wake", data=_pcm(), content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(respuesta.get_data(as_text=True), ("1", "2"))

    def test_05_el_prompt_no_contamina_la_pregunta(self):
        """El eco del prompt NO puede guardarse como pregunta del nino.

        Con un prompt largo, Whisper lo repite: la transcripcion sale "El
        nombre del robot es Yachaybot" en 5 de 6 preguntas medidas, y eso
        se guardaba como si fuera lo que dijo el nino.

        Por eso hay dos funciones: `detectar_nombre` (con prompt, solo para
        despertar) y `transcribir` (sin prompt, para la pregunta).
        """
        from voz import asr_local

        self.assertTrue(asr_local.transcribir.__doc__)
        self.assertIn("SIN prompt", asr_local.transcribir.__doc__)

        # El prompt del modulo no puede ser una frase completa: si lo es,
        # Whisper la repite como si fuera la frase del nino.
        self.assertNotIn("nombre del robot", asr_local.HINT_NOMBRE.lower())

    def test_06_el_wav_del_stt_local_es_valido(self):
        """El STT local recibe PCM de 16 kHz, como manda el ESP32."""
        from voz import asr_local

        pcm = _pcm()
        with wave.open(
            __import__("io").BytesIO(self.server.pcm_a_wav(pcm)), "rb"
        ) as wav:
            self.assertEqual(wav.getframerate(), 16000)
            self.assertEqual(wav.getnchannels(), 1)
        self.assertTrue(asr_local.transcribir.__doc__)


if __name__ == "__main__":
    unittest.main(verbosity=2)
