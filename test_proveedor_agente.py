"""Pruebas del proveedor por defecto y del diagnostico del 503.

El agente devolvia "No se pudo conectar con el modelo" cuando la causa real
era que el proveedor configurado no existia en la maquina. Estos tests
fijan que el sistema:

1. Elige un proveedor que este disponible en esta maquina.
2. Explica en el mensaje de error que proveedor uso y por que fallo,
   en vez de un mensaje generico que no dice nada.
3. No confunde "me falta la clave" con "no puedo conectarme".

Ejecutar: python -m unittest -v test_proveedor_agente.py
"""

import os
import unittest
from unittest.mock import patch

from web.agente import AgentError, ModeloHTTP


class ProveedorPorDefecto(unittest.TestCase):
    """El proveedor por defecto tiene que existir en esta maquina."""

    def test_01_el_proveedor_por_defecto_esta_admitido(self):
        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertIn(modelo.provider, ("ollama", "groq", "minimax"))

    def test_02_ollama_solo_es_el_defecto_si_esta_instalado(self):
        """Ollama no esta instalado en esta maquina: no puede ser el
        proveedor por defecto, porque el agente siempre fallaria."""
        import shutil

        if shutil.which("ollama"):
            self.skipTest("Ollama esta instalado: el default puede ser ollama")

        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertNotEqual(modelo.provider, "ollama")

    def test_03_se_puede_forzar_cualquier_proveedor(self):
        for proveedor in ("ollama", "groq", "minimax"):
            modelo = ModeloHTTP(provider=proveedor, key="k")
            self.assertEqual(modelo.provider, proveedor)

    def test_04_el_entorno_manda_sobre_el_defecto(self):
        with patch.dict(os.environ, {"YACHAYBOT_AGENT_PROVIDER": "minimax"}):
            modelo = ModeloHTTP(key="k")
        self.assertEqual(modelo.provider, "minimax")


class DiagnosticoDelError(unittest.TestCase):
    """El error debe decir que paso, no solo que algo fallo."""

    def test_01_el_error_de_conexion_dice_el_proveedor(self):
        """Un mensaje generico hace que el docente revise Ollama siempre."""
        modelo = ModeloHTTP(provider="minimax", key="k")

        class ErrorDeConexion:
            def raise_for_status(self):
                raise __import__("requests").RequestException("no hay red")

        with patch("web.agente.requests.post", return_value=ErrorDeConexion()):
            with self.assertRaises(AgentError) as contexto:
                modelo([{"role": "user", "content": "hola"}])

        self.assertEqual(contexto.exception.code, "modelo_no_disponible")
        self.assertIn("minimax", str(contexto.exception).lower())

    def test_02_sin_clave_el_error_dice_que_falta_la_clave(self):
        """Falta de clave y falta de conexion son dos cosas distintas."""
        modelo = ModeloHTTP(provider="minimax", key="")
        with self.assertRaises(AgentError) as contexto:
            modelo([{"role": "user", "content": "hola"}])

        self.assertEqual(contexto.exception.code, "configuracion")
        self.assertIn("clave", str(contexto.exception).lower())

    def test_03_el_error_dice_como_resolverlo(self):
        """El mensaje debe indicar la accion, no solo el sintoma."""
        modelo = ModeloHTTP(provider="minimax", key="")

        with self.assertRaises(AgentError) as contexto:
            modelo([{"role": "user", "content": "hola"}])

        mensaje = str(contexto.exception)
        self.assertTrue(
            "YACHAYBOT_AGENT_PROVIDER" in mensaje
            or "MINIMAX_API_KEY" in mensaje,
            f"El mensaje no dice como resolverlo: {mensaje}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
