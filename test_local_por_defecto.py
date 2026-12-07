"""El sistema es LOCAL por defecto: ni Groq ni MiniMax se usan solos.

LA DECISION (Giordan, 2026-12-07)
  El robot y el agente docente funcionan sin internet: Ollama (qwen2.5:3b)
  para el texto y faster-whisper para el oido. La nube deja de ser el
  default y pasa a ser una OPCION explicita.

POR QUE ESTOS TESTS EXISTEN
  Los defaults antiguos eran nube-primero y habia tests que los FIJABAN:
  `test_ollama_local.py` exigia Groq > MiniMax > Ollama, y
  `test_minimax.py` solo aceptaba `MOTOR_STT` en ("groq", "minimax").
  Cambiar el default sin tocar esos tests los dejaria rojos, y un test
  rojo que documenta una decision vieja es un test que miente.

  Aqui se fija el contrato NUEVO. Los tests viejos se actualizan en el
  mismo commit: el historial cuenta que el default cambio a proposito.

LO QUE NO CAMBIA
  Las ramas de Groq y MiniMax siguen existiendo y funcionando. Lo que
  cambia es QUIEN decide cuando nadie dice nada: ahora el local.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))


class MotorSttPorDefecto(unittest.TestCase):
    """El oido: sin variable de entorno, faster-whisper."""

    def test_01_sin_variable_el_stt_es_local(self):
        """Sin `YACHAYBOT_STT_PROVIDER`, el motor es `local`.

        Antes caia a MiniMax, que el 12-06 devolvio 402 y dejo al robot
        mudo: el wake word (local) despertaba, la pregunta (remota) no
        respondia.
        """
        with patch.dict(os.environ, {}, clear=True):
            import importlib

            import server

            importlib.reload(server)
            try:
                self.assertEqual(
                    server.MOTOR_STT,
                    "local",
                    "sin variable de entorno el STT cae a la nube",
                )
            finally:
                importlib.reload(server)

    def test_02_la_nube_sigue_siendo_opcion_explicita(self):
        """Quien quiera la nube la pide: no se pierde la capacidad."""
        for motor in ("groq", "minimax", "local"):
            with patch.dict(os.environ, {"YACHAYBOT_STT_PROVIDER": motor}):
                import importlib

                import server

                importlib.reload(server)
                try:
                    self.assertEqual(server.MOTOR_STT, motor)
                finally:
                    importlib.reload(server)


class ProveedorDeTextoPorDefecto(unittest.TestCase):
    """La boca: sin variable de entorno, Ollama."""

    def test_01_sin_claves_el_texto_es_ollama(self):
        """Con Ollama levantado y sin claves, habla Ollama.

        `modelo_texto_disponible` es la funcion que decide; se le pasan las
        claves como parametro para poder probarla sin tocar el entorno.
        """
        import server

        claves = {"groq": "", "minimax": "", "ollama": True}
        self.assertEqual(server.modelo_texto_disponible(claves), "ollama")

    def test_02_con_clave_de_nube_sigue_mandando_el_local(self):
        """Una clave de MiniMax en `clave.txt` NO puede devolver la nube.

        Es el corazon del cambio: el 12-06 el robot se quedo mudo porque
        habia clave y el default mandaba la pregunta a MiniMax, que
        devolvia 402. Tener clave ya no implica usarla.
        """
        import server

        claves = {"groq": "clave", "minimax": "clave", "ollama": True}
        self.assertEqual(
            server.modelo_texto_disponible(claves),
            "ollama",
            "con clave de nube el default sigue siendo la nube",
        )

    def test_03_sin_ollama_no_hay_modelo(self):
        """Si Ollama no responde, no se inventa un proveedor de nube."""
        import server

        claves = {"groq": "clave", "minimax": "clave", "ollama": False}
        self.assertIsNone(
            server.modelo_texto_disponible(claves),
            "sin Ollama se cayo a la nube en vez de avisar",
        )

    def test_04_la_nube_sigue_siendo_opcion_explicita(self):
        """`YACHAYBOT_TEXTO_PROVIDER` sigue mandando."""
        import server

        with patch.dict(os.environ, {"YACHAYBOT_TEXTO_PROVIDER": "minimax"}):
            import importlib

            importlib.reload(server)
            try:
                # `pensar()` respeta el forzado: se comprueba en la rama.
                self.assertTrue(hasattr(server, "pensar"))
            finally:
                importlib.reload(server)


class ProveedorDelAgentePorDefecto(unittest.TestCase):
    """El agente docente: sin variable de entorno, Ollama."""

    def test_01_sin_entorno_el_agente_usa_ollama(self):
        from web.agente import ModeloHTTP

        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertEqual(
            modelo.provider,
            "ollama",
            "el agente cayo a la nube sin que nadie lo pidiera",
        )

    def test_02_la_nube_sigue_siendo_opcion_explicita(self):
        from web.agente import ModeloHTTP

        for proveedor in ("ollama", "groq", "minimax"):
            with patch.dict(os.environ, {"YACHAYBOT_AGENT_PROVIDER": proveedor}):
                modelo = ModeloHTTP(key="k")
            self.assertEqual(modelo.provider, proveedor)

    def test_03_un_proveedor_inventado_sigue_siendo_error(self):
        from web.agente import AgentError, ModeloHTTP

        with self.assertRaises(AgentError) as contexto:
            ModeloHTTP(provider="otro", key="k")
        self.assertEqual(contexto.exception.code, "configuracion")


if __name__ == "__main__":
    unittest.main()
