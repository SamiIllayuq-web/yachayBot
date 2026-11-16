"""Pruebas de la ruta real de audio del servidor.

Este archivo cubre el camino que `test_ciclo.py` no alcanza: alli se mockean
`transcribir` y `sintetizar`, asi que el codigo que convierte PCM a WAV nunca
se ejecuta. Aqui se ejercita de verdad, sin dobles, porque un `NameError` en
esa funcion solo aparece en runtime con audio real, que es justo lo que se
va a demostrar en la sustentacion.

La v1 tenia `import io` en `server.py`; al reescribir el modulo como
composition root se perdio y `pcm_a_wav()`/`sintetizar_en_memoria()` quedaron
llamando a `io.BytesIO()` sin el modulo importado.
"""

import io
import os
import unittest
import wave
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class AudioReal(unittest.TestCase):
    """La conversion de audio debe funcionar sin ningun doble de prueba."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
        os.environ.setdefault("YACHAYBOT_TOKEN", "")
        os.environ.setdefault("GROQ_API_KEY", "")
        import server

        cls.server = server

    def test_01_pcm_a_wav_devuelve_un_wav_valido(self):
        """`pcm_a_wav` no puede depender de un modulo que no importo."""
        pcm = b"\x00\x00" * 1600  # 0.1 s a 16 kHz
        wav_bytes = self.server.pcm_a_wav(pcm)

        self.assertIsInstance(wav_bytes, bytes)
        self.assertGreater(len(wav_bytes), len(pcm))
        # El WAV debe poder releerse: cabecera RIFF + formato PCM.
        with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getframerate(), self.server.SAMPLE_RATE_ENTRADA)
            self.assertEqual(len(wav.readframes(wav.getnframes())), len(pcm))

    def test_02_sintetizar_en_memoria_usa_io_en_la_ruta_wav(self):
        """La rama WAV de `sintetizar_en_memoria` tambien necesita `io`.

        Se simula una voz de Piper sin `synthesize_stream_raw` y que no
        produce fragmentos por el iterador: esa es exactamente la combinacion
        que cae en la rama `io.BytesIO()`. Si `io` no estuviera importado,
        aqui fallaria con `NameError`, no con un error de asercion.
        """
        muestras = b"\x01\x02" * 100

        class VozSinStream:
            """Voz de Piper con la API antigua: escribe en el archivo WAV."""

            def synthesize(self, texto, archivo=None):
                if archivo is None:
                    # El iterador no devuelve fragmentos: la rama "trozos"
                    # queda vacia y se cae a la ruta del archivo WAV.
                    return iter(())
                archivo.setnchannels(1)
                archivo.setsampwidth(2)
                archivo.setframerate(22050)
                archivo.writeframes(muestras)
                return None

        with patch.object(
            self.server, "cargar_voz_en_memoria", return_value=VozSinStream()
        ):
            pcm, rate = self.server.sintetizar_en_memoria("hola")

        self.assertEqual(pcm, muestras)
        self.assertEqual(rate, 22050)


if __name__ == "__main__":
    unittest.main(verbosity=2)
