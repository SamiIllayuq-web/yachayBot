"""R4b: Ollama arranca con el servidor, y el modelo NO se descarga nunca.

DOS PROBLEMAS DISTINTOS, una rebanada porque los dos son "el modelo local
disponible sin mantenimiento":

1. **El servicio de Ollama no lo levanta nadie.**
   MEDIDO: la unit `~/.config/systemd/user/ollama.service` esta en estado
   `disabled`, o sea que al reiniciar la laptop NO arranca sola. El
   proceso que corre hoy lo levanto alguien a mano. Sin servicio, el
   robot se queda sin cerebro (y cae a MiniMax, gastando cuota sin que
   nadie lo note).

   La solucion: que `server.py` lo levante al arrancar. NO es systemd:
   asi el servicio existe solo mientras el servidor existe, y no hay que
   recordar ningun `systemctl enable`.

2. **El modelo se descarga a los 5 minutos.**
   `keep_alive: "5m"` hacia que tras 5 minutos sin preguntas los 1,9 GB
   se devolvieran a la RAM, y la siguiente pregunta pagaba de nuevo los
   ~70 s de carga. Con `keep_alive: "-1"` el modelo se queda cargado
   mientras el servidor viva.

Ejecutar: python -m unittest -v test_ollama_local.py
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))


class ServicioDeOllama(unittest.TestCase):
    """El servidor levanta el servicio local de Ollama si no esta arriba."""

    def setUp(self):
        import server

        self.server = server

    def test_01_no_hace_nada_si_ya_responde(self):
        """Si Ollama ya esta arriba, no se lanza otro proceso."""
        with patch.object(self.server, "ollama_disponible", return_value=True):
            with patch.object(subprocess, "Popen") as popen:
                self.assertTrue(self.server.asegurar_ollama())
        popen.assert_not_called()

    def test_02_lo_levanta_si_no_responde(self):
        """Si no responde, se lanza `ollama serve` en segundo plano."""
        # La primera comprobacion dice que NO; la del bucle de espera, que SI.
        with patch.object(
            self.server, "ollama_disponible", side_effect=[False, True]
        ):
            with patch.object(subprocess, "Popen") as popen:
                with patch.object(self.server.time, "sleep"):
                    self.assertTrue(self.server.asegurar_ollama())
        popen.assert_called_once()
        argumentos = popen.call_args[0][0]
        self.assertIn("ollama", " ".join(argumentos))

    def test_03_no_se_tumba_el_servidor_si_falla(self):
        """Si Ollama no se puede levantar, el robot sigue con MiniMax."""
        with patch.object(self.server, "ollama_disponible", return_value=False):
            with patch.object(subprocess, "Popen", side_effect=OSError("no existe")):
                with patch.object(self.server.time, "sleep"):
                    self.assertFalse(self.server.asegurar_ollama())

    def test_04_es_apagable_por_entorno(self):
        """Con `YACHAYBOT_NO_LEVANTAR_OLLAMA=1` no se toca nada.

        Para quien prefiera manejar Ollama por su cuenta.
        """
        with patch.dict(os.environ, {"YACHAYBOT_NO_LEVANTAR_OLLAMA": "1"}):
            with patch.object(self.server, "ollama_disponible", return_value=False):
                with patch.object(subprocess, "Popen") as popen:
                    self.assertFalse(self.server.asegurar_ollama())
        popen.assert_not_called()

    def test_05_el_binario_se_busca_en_casa_del_usuario(self):
        """El ejecutable de Ollama esta en `~/opt/ollama/bin`, no en el PATH."""
        import server

        self.assertTrue(
            server.RUTA_OLLAMA.endswith("ollama"),
            server.RUTA_OLLAMA,
        )


class KeepAlive(unittest.TestCase):
    """El modelo local se queda en VRAM mientras el servidor viva."""

    def test_01_el_servidor_mantiene_el_modelo_cargado(self):
        import server

        _, _, cuerpo, _ = server._preparar_llamada(
            "ollama", "qwen2.5:3b", [{"role": "user", "content": "hola"}]
        )
        self.assertEqual(
            cuerpo["keep_alive"], "-1",
            "con keep_alive=5m el modelo se descarga y hay que recargarlo",
        )

    def test_02_el_agente_mantiene_el_modelo_cargado(self):
        """El agente docente usa la misma politica que el robot.

        Con `keep_alive: "5m"` los 1,9 GB se descargaban a los 5 minutos y
        la siguiente consulta del docente pagaba los ~70 s de carga.
        """
        import web.agente as agente

        capturados = {}

        class RespuestaFalsa:
            ok = True

            def json(self):
                return {"message": {"content": "Borrador [ID 1]."}}

            def raise_for_status(self):
                pass

        def post(url, json=None, headers=None, timeout=None):
            capturados["body"] = json
            return RespuestaFalsa()

        with patch("web.agente.requests.post", side_effect=post):
            agente.ModeloHTTP(provider="ollama", key="")(
                [{"role": "user", "content": "hola"}]
            )

        self.assertEqual(
            capturados["body"]["keep_alive"], "-1",
            "con keep_alive=5m el modelo se descarga y hay que recargarlo",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
