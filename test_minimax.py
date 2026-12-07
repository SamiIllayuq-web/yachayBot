"""Pruebas del proveedor MiniMax.

MiniMax expone una API compatible con OpenAI en
https://api.minimax.io/v1. Se anade como proveedor del agente docente y
como motor de transcripcion (STT), sin cambiar los contratos que el
agente ya cumple: misma herramienta, mismos codigos de error.

Ejecutar: python -m unittest -v test_minimax.py
"""

import os
import unittest
from unittest.mock import patch

from web.agente import AgentError, ModeloHTTP


class ProveedorMinimax(unittest.TestCase):
    """El adaptador debe hablar el dialecto de MiniMax."""

    def test_01_minimax_es_un_proveedor_admitido(self):
        modelo = ModeloHTTP(provider="minimax", key="k")
        self.assertEqual(modelo.provider, "minimax")

    def test_02_la_url_por_defecto_es_la_de_minimax(self):
        modelo = ModeloHTTP(provider="minimax", key="k")
        self.assertEqual(modelo.base, "https://api.minimax.io/v1")

    def test_03_el_modelo_por_defecto_es_minimax_m3(self):
        modelo = ModeloHTTP(provider="minimax", key="k")
        self.assertEqual(modelo.model, "MiniMax-M3")

    def test_04_la_url_se_puede_forzar_por_entorno(self):
        with patch.dict(os.environ, {"YACHAYBOT_MINIMAX_BASE_URL": "http://x/v1"}):
            modelo = ModeloHTTP(provider="minimax", key="k")
        self.assertEqual(modelo.base, "http://x/v1")

    def test_05_sin_clave_falla_con_codigo_estable(self):
        modelo = ModeloHTTP(provider="minimax", key="")
        with self.assertRaises(AgentError) as contexto:
            modelo([{"role": "user", "content": "hola"}])
        self.assertEqual(contexto.exception.code, "configuracion")
        self.assertEqual(contexto.exception.status, 503)

    def test_06_la_peticion_usa_el_dialecto_de_chat_completions(self):
        """MiniMax usa /chat/completions y no acepta `temperature`."""
        modelo = ModeloHTTP(provider="minimax", key="k", model="MiniMax-M3")

        capturado = {}

        class RespuestaFalsa:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Listo.",
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": "resumir_historial",
                                            "arguments": "{}",
                                        }
                                    }
                                ],
                            }
                        }
                    ]
                }

        def fake_post(url, json=None, headers=None, timeout=None):
            capturado["url"] = url
            capturado["json"] = json
            capturado["headers"] = headers
            return RespuestaFalsa()

        with patch("web.agente.requests.post", side_effect=fake_post):
            mensaje = modelo([{"role": "user", "content": "resume"}])

        self.assertTrue(capturado["url"].endswith("/chat/completions"))
        self.assertEqual(capturado["json"]["model"], "MiniMax-M3")
        self.assertNotIn("temperature", capturado["json"])
        self.assertNotIn("max_completion_tokens", capturado["json"])
        self.assertIn("tools", capturado["json"])
        self.assertEqual(capturado["headers"]["Authorization"], "Bearer k")
        # La respuesta debe traer el tool_call intacto.
        self.assertEqual(mensaje["tool_calls"][0]["function"]["name"], "resumir_historial")

    def test_07_el_razonamiento_se_ignora_sin_romper(self):
        """MiniMax-M3 devuelve `reasoning_content` aparte del contenido."""
        modelo = ModeloHTTP(provider="minimax", key="k")

        class RespuestaFalsa:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Resumen.",
                                "reasoning_content": "pienso...",
                            }
                        }
                    ]
                }

        with patch("web.agente.requests.post", return_value=RespuestaFalsa()):
            mensaje = modelo([{"role": "user", "content": "resume"}])

        self.assertEqual(mensaje["content"], "Resumen.")

    def test_09_el_razonamiento_think_se_quita_del_contenido(self):
        """MiniMax-M3 mete el razonamiento dentro de `content`.

        Sin limpiarlo, el agente leeria en voz alta su propio pensamiento
        ("We need use tool available...") en vez del borrador docente.
        """
        modelo = ModeloHTTP(provider="minimax", key="k")

        class RespuestaFalsa:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "<think>We need summarize.</think>\n\nBorrador para el docente.",
                            }
                        }
                    ]
                }

        with patch("web.agente.requests.post", return_value=RespuestaFalsa()):
            mensaje = modelo([{"role": "user", "content": "resume"}])

        self.assertNotIn("<think>", mensaje["content"])
        self.assertNotIn("We need summarize", mensaje["content"])
        self.assertIn("Borrador para el docente.", mensaje["content"])

    def test_10_si_solo_hay_razonamiento_queda_vacio(self):
        """Un content que era solo razonamiento debe quedar vacio."""
        modelo = ModeloHTTP(provider="minimax", key="k")

        class RespuestaFalsa:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "<think>solo razonamiento</think>",
                            }
                        }
                    ]
                }

        with patch("web.agente.requests.post", return_value=RespuestaFalsa()):
            mensaje = modelo([{"role": "user", "content": "resume"}])

        self.assertEqual(mensaje["content"], "")

    def test_08_un_proveedor_desconocido_sigue_siendo_error_de_configuracion(self):
        with self.assertRaises(AgentError) as contexto:
            ModeloHTTP(provider="otro", key="k")
        self.assertEqual(contexto.exception.code, "configuracion")


class TranscripcionMinimax(unittest.TestCase):
    """MiniMax tambien puede transcribir el audio del robot (ASR)."""

    def setUp(self):
        import server

        self.server = server

    def test_01_el_motor_stt_es_configurable(self):
        """El motor de transcripcion se elige por variable de entorno.

        El default es `local` (faster-whisper) desde el 2026-12-07: la nube
        es opcion explicita, no un default. Aqui se comprueba que la rama de
        MiniMax sigue admitida, no que sea el default.
        """
        self.assertIn(self.server.MOTOR_STT, ("local", "groq", "minimax"))

    def test_02_minimax_usa_el_modelo_asr_1_0(self):
        self.assertEqual(self.server.MODELO_STT_MINIMAX, "asr-1.0")

    def test_03_la_transcripcion_de_minimax_devuelve_el_texto(self):
        """La respuesta de MiniMax trae el texto en el campo `text`."""
        pcm = b"\x00\x00" * 1600

        class RespuestaFalsa:
            def raise_for_status(self):
                return None

            def json(self):
                return {"text": "que hora es", "duration": 0.1}

        capturado = {}

        class SesionFalsa:
            def post(self, url, files=None, data=None, headers=None, timeout=None):
                capturado["url"] = url
                capturado["data"] = data
                capturado["files"] = files
                capturado["headers"] = headers
                return RespuestaFalsa()

        with patch.object(self.server, "MINIMAX_API_KEY", "clave-de-prueba"):
            with patch.object(self.server, "GROQ_SESSION", SesionFalsa()):
                texto = self.server.transcribir_minimax(pcm)

        self.assertEqual(texto, "que hora es")
        self.assertTrue(capturado["url"].endswith("/v1/speech_to_text"))
        self.assertEqual(capturado["data"]["model"], "asr-1.0")
        self.assertEqual(capturado["headers"]["Authorization"], "Bearer clave-de-prueba")
        # El archivo se envia como WAV: el PCM crudo no lo acepta la API.
        self.assertEqual(capturado["files"]["file"][0], "audio.wav")

    def test_04_sin_clave_de_minimax_da_un_error_claro(self):
        with patch.object(self.server, "MINIMAX_API_KEY", ""):
            with self.assertRaises(RuntimeError) as contexto:
                self.server.transcribir_minimax(b"\x00\x00" * 1600)
        self.assertIn("MiniMax", str(contexto.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
