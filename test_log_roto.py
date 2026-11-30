"""Pruebas de que el servidor NO se cae cuando su stdout esta roto.

El sintoma que se vio en la demo: el ESP32 decia "Wake: frase ignorada"
y el log del monitor no daba ninguna pista. La causa real era otra: el
stdout del servidor apuntaba a un pipe SIN lector (lo dejo una sesion
anterior), asi que cada `print()` de `/wake` lanzaba `BrokenPipeError`.
La ruta devolvia 500 y el firmware, que solo mira el codigo HTTP,
traducía cualquier cosa que no fuera 200 como "frase ignorada".

O sea: el log del monitor MENTIA sobre el motivo. El robot si estaba
hablando con el servidor; el servidor se caia al escribir el log.

Aqui se fija que un fallo de escritura del log nunca puede tumbar una
ruta del robot. El log es un efecto secundario: perderlo no puede
convertir una deteccion correcta en un fallo.
"""

import io
import os
import unittest
import wave
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class LogRoto(unittest.TestCase):
    """Escribir en el log no puede romper la respuesta del servidor."""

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

    def _pcm(self, segundos=1.0):
        """Audio PCM de 16 kHz con un patron de voz (no silencio puro)."""
        import numpy as np

        muestras = np.zeros(int(16000 * segundos), dtype=np.int16)
        for i in range(len(muestras)):
            muestras[i] = int(8000 * ((i % 200) < 100) * 0.5)
        return muestras.tobytes()

    def test_01_wake_devuelve_200_aunque_el_log_este_roto(self):
        """`/wake` no puede devolver 500 solo porque `print` falla.

        Aqui el ASR esta simulado: lo que se prueba es que la escritura del
        log no decide el codigo de respuesta.
        """
        pcm = self._pcm()

        def print_roto(*args, **kwargs):
            raise BrokenPipeError(32, "Broken pipe")

        with patch.object(self.server, "transcribir", return_value="Yachaybot que hora es"), \
                patch.object(self.server, "contiene_wake_word", return_value=True), \
                patch("builtins.print", side_effect=print_roto):
            respuesta = self.cliente.post(
                "/wake", data=pcm, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(respuesta.get_data(as_text=True), ("1", "2"))

    def test_02_talk_devuelve_200_aunque_el_log_este_roto(self):
        """`/talk` tampoco puede depender de que el log funcione."""
        pcm = self._pcm()

        def print_roto(*args, **kwargs):
            raise BrokenPipeError(32, "Broken pipe")

        with patch.object(self.server, "transcribir", return_value="que hora es"), \
                patch.object(self.server, "sintetizar", return_value=pcm), \
                patch.object(self.server, "registrar_interaccion", return_value=1), \
                patch("builtins.print", side_effect=print_roto):
            respuesta = self.cliente.post(
                "/talk", data=pcm, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)

    def test_03_el_log_usa_una_salida_que_no_se_rompe(self):
        """El servidor escribe en su propio archivo, no en un pipe heredado.

        Si el log depende de un pipe que el shell dejo abierto, cualquier
        reinicio de la sesion que lo creo lo deja sin lector y tumba las
        rutas. El servidor debe tener su propia salida estable.
        """
        import server

        # El servidor debe exponer una forma de escribir el log que nunca
        # levante excepcion, aunque la salida estandar este rota.
        self.assertTrue(hasattr(server, "registrar_log"))

        class SalidaMuerta:
            def write(self, texto):
                raise BrokenPipeError(32, "Broken pipe")

            def flush(self):
                raise BrokenPipeError(32, "Broken pipe")

        original = server.SALIDA_LOG
        try:
            server.SALIDA_LOG = SalidaMuerta()
            server.registrar_log("[wake] prueba")
        finally:
            server.SALIDA_LOG = original

    def test_04_el_wav_de_prueba_es_valido(self):
        """Sanidad: el audio que se usa en las pruebas es WAV de verdad."""
        with wave.open(io.BytesIO(self.server.pcm_a_wav(self._pcm())), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getframerate(), 16000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
