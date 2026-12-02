"""R6: el robot 100 % local. La oreja (STT) y el log honesto.

Dos cambios, un archivo, porque son el mismo incremento: "el robot
funciona sin internet".

1. `MOTOR_STT` acepta `"local"`: la pregunta se transcribe con
   faster-whisper, sin internet. Antes solo habia "groq" y "minimax", los
   dos de la nube.
2. El log dice QUE proveedor fallo, no siempre "Error de Groq".

Que la oreja sea local importa porque el wake word ya lo era: la pregunta
era la ultima parte que depended de internet. MEDIDO: sin esto, aunque
el texto y la voz sean locales, la oreja sigue siendo remota.

La voz quechua (Piper con espeak `qu`) va en `test_robot_quechua_local.py`
(R7): es otro incremento.
"""

import os
import sys
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))


class TestMotorSttLocal(unittest.TestCase):
    """La oreja puede ser local: sin internet, sin clave de API."""

    def test_local_es_un_motor_valido(self):
        import server

        with patch.dict(os.environ, {"YACHAYBOT_STT_PROVIDER": "local"}):
            import importlib

            importlib.reload(server)
            self.assertEqual(server.MOTOR_STT, "local")

    def test_local_transcribe_usa_whisper_local(self):
        """Con motor local, la pregunta se transcribe SIN llamar a la red.

        La funcion se llama `transcribir_pregunta_local`: la otra,
        `transcribir_local`, es la del wake word (con prompt del nombre).
        """
        import server

        with patch.object(server, "transcribir_pregunta_local", return_value="hola") as local:
            with patch.object(server, "transcribir_minimax") as remoto:
                with patch.object(server, "transcribir_groq", create=True) as groq:
                    texto = server.transcribir(b"\x00\x01" * 4000)
        self.assertEqual(texto, "hola")
        local.assert_called_once()
        remoto.assert_not_called()
        groq.assert_not_called()

    def test_transcribe_local_devuelve_texto_vacio_sin_audio(self):
        import server

        self.assertEqual(server.transcribir(b""), "")

    def test_el_wake_word_sigue_siendo_local(self):
        """El wake word ya era local; no debe romperse al anadir la rama."""
        import server

        with patch.object(server, "transcribir_local", return_value="Yachaybot, hola"):
            with patch.object(server, "transcribir", return_value="Yachaybot, hola"):
                texto = server.transcribir_wake(b"\x00\x01" * 4000)
        self.assertIn("Yachaybot", texto)



class TestLogHonesto(unittest.TestCase):
    """El log dice QUE proveedor fallo, no siempre "Error de Groq"."""

    def setUp(self):
        import server

        self.server = server
        server.app.testing = True
        self.cliente = server.app.test_client()

    def test_el_log_menciona_el_proveedor_real(self):
        """El `except` de `/talk` dice si fallo Groq o MiniMax.

        El mismo `except requests.HTTPError` cubre a los dos proveedores
        remotos, asi que escribir siempre "Error de Groq" señalaba al
        proveedor equivocado: con la cuota de MiniMax agotada (429), el
        log decia "Groq" y se buscaba el problema en el sitio equivocado.
        """
        import requests

        import server

        class RespuestaFalsa:
            status_code = 429
            text = "Token Plan usage limit reached"
            ok = False
            url = "https://api.minimax.io/v1/chat/completions"

            def raise_for_status(self):
                raise requests.HTTPError(response=self)

        error = requests.HTTPError("429")
        error.response = RespuestaFalsa()

        with patch.object(server, "registrar_log") as log:
            with patch.object(server, "transcribir", return_value="hola"):
                with patch.object(server, "responder", side_effect=error):
                    with patch.object(server, "guardar_interaccion"):
                        self.cliente.post(
                            "/talk",
                            data=b"\x00\x01" * 8000,
                            content_type="application/octet-stream",
                        )

        mensajes = " ".join(str(c) for c in log.call_args_list)
        self.assertIn("MiniMax", mensajes)
        self.assertNotIn("Error de Groq", mensajes)

    def test_el_log_gsays_groq_cuando_falla_groq(self):
        """Si el que falla es Groq, el log lo dice."""
        import requests

        import server

        class RespuestaFalsa:
            status_code = 429
            text = "Rate limit reached"
            ok = False
            url = "https://api.groq.com/openai/v1/chat/completions"

            def raise_for_status(self):
                raise requests.HTTPError(response=self)

        error = requests.HTTPError("429")
        error.response = RespuestaFalsa()

        with patch.object(server, "registrar_log") as log:
            with patch.object(server, "transcribir", return_value="hola"):
                with patch.object(server, "responder", side_effect=error):
                    with patch.object(server, "guardar_interaccion"):
                        self.cliente.post(
                            "/talk",
                            data=b"\x00\x01" * 8000,
                            content_type="application/octet-stream",
                        )

        mensajes = " ".join(str(c) for c in log.call_args_list)
        self.assertIn("Groq", mensajes)


if __name__ == "__main__":
    unittest.main()
