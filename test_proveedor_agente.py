"""Pruebas del contrato con el proveedor: el mensaje de la herramienta.

MiniMax expone una API compatible con OpenAI, pero en UN punto no:
el resultado de la herramienta debe traer `tool_call_id` (el identificador
de la llamada que se esta respondiendo). Con `tool_name` en su lugar
responde 400 ("tool result's tool id() not found"), y el agente reportaba
eso como "No se pudo conectar con el modelo minimax", un mensaje que
manda a revisar la clave cuando el problema es el formato.

Ejecutar: python -m unittest -v test_proveedor_agente.py
"""

import json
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


class ProveedorDeLaRutaWeb(unittest.TestCase):
    """La ruta /api/agente debe usar el proveedor que existe.

    El default estaba fijado en "ollama" dentro de la ruta, ignorando la
    logica de `_proveedor_por_defecto`. Con Ollama no instalado, el agente
    respondia 503 "Ollama no esta instalado" aunque la clave de MiniMax
    estuviera disponible en clave.txt.

    Es el mismo bug que traia el arranque por script de la v1: el default
    debe salir de un solo sitio.
    """

    def test_01_la_ruta_no_fija_ollama_a_mano(self):
        """El default de la ruta debe salir de `_proveedor_por_defecto`.

        Se busca el patron que realmente rompe: el fallback "ollama" como
        valor por defecto de `os.environ.get`. Un simple `'"ollama"'` en el
        codigo no sirve: puede aparecer en un comentario.
        """
        import inspect

        from web import agente as modulo

        fuente = inspect.getsource(modulo.registrar_agente)
        self.assertNotIn(
            'YACHAYBOT_AGENT_PROVIDER", "ollama"',
            fuente,
            "la ruta web fija el proveedor a mano en vez de resolverlo",
        )
        self.assertIn(
            "_proveedor_por_defecto()",
            fuente,
            "la ruta web no usa la resolucion comun de proveedor",
        )

    def test_02_el_proveedor_se_resuelve_como_en_el_resto(self):
        """Sin variable de entorno y sin Ollama, debe resolverse MiniMax."""
        import shutil

        from web.agente import ModeloHTTP

        if shutil.which("ollama"):
            self.skipTest("Ollama esta instalado: el default puede ser ollama")

        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertNotEqual(modelo.provider, "ollama")


class MensajeDeLaHerramienta(unittest.TestCase):
    """El resultado de la herramienta debe llevar `tool_call_id`.

    Es el formato de OpenAI y el que MiniMax exige. Con `tool_name` en su
    lugar, MiniMax responde 400 y el ciclo del agente se rompe en la
    segunda ronda.
    """

    def _mensajes_del_ciclo(self, provider):
        """Corre el ciclo del agente con un modelo de prueba.

        Se devuelve la lista de mensajes que el agente le envio al modelo,
        para poder inspeccionar el mensaje de la herramienta.
        """
        from web import agente as modulo

        enviados = []

        class ModeloDePrueba:
            def __init__(self):
                self.rondas = 0

            def __call__(self, messages):
                enviados.append([dict(m) for m in messages])
                self.rondas += 1
                if self.rondas == 1:
                    return {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call-123",
                                "type": "function",
                                "function": {"name": "resumir_historial", "arguments": "{}"},
                            }
                        ],
                    }
                return {
                    "role": "assistant",
                    "content": "Hubo consultas de matematicas [ID 1] y [ID 2].",
                }

        resumen = {
            "total": 2,
            "muestra": [{"id": 1, "pregunta": "a"}, {"id": 2, "pregunta": "b"}],
        }
        with patch.object(modulo, "leer_resumen", return_value=resumen):
            modulo.ejecutar(
                {
                    "solicitud": "resume",
                    "tarea": "informe",
                    "todo_historial": False,
                    "desde": "2026-10-16",
                    "hasta": "2026-11-30",
                    "tema": "Todos",
                    "grado": "",
                    "cantidad": None,
                },
                ModeloDePrueba(),
                provider=provider,
            )
        return enviados

    def test_01_el_mensaje_de_la_herramienta_lleva_tool_call_id(self):
        """MiniMax exige `tool_call_id`: sin eso responde 400."""
        enviados = self._mensajes_del_ciclo("minimax")
        mensajes_de_herramienta = [
            m for ronda in enviados for m in ronda if m.get("role") == "tool"
        ]
        self.assertTrue(mensajes_de_herramienta, "el ciclo no llamo a la herramienta")
        for mensaje in mensajes_de_herramienta:
            self.assertIn(
                "tool_call_id",
                mensaje,
                "el mensaje de la herramienta no lleva tool_call_id",
            )
            self.assertEqual(mensaje["tool_call_id"], "call-123")

    def test_02_groq_tambien_usa_tool_call_id(self):
        """Groq ya lo usaba: no debe romperse."""
        enviados = self._mensajes_del_ciclo("groq")
        mensajes_de_herramienta = [
            m for ronda in enviados for m in ronda if m.get("role") == "tool"
        ]
        self.assertTrue(mensajes_de_herramienta)
        for mensaje in mensajes_de_herramienta:
            self.assertEqual(mensaje.get("tool_call_id"), "call-123")

    def test_03_el_contenido_de_la_herramienta_es_json_valido(self):
        """El contenido debe ser el resumen serializado, no texto suelto."""
        enviados = self._mensajes_del_ciclo("minimax")
        mensajes_de_herramienta = [
            m for ronda in enviados for m in ronda if m.get("role") == "tool"
        ]
        for mensaje in mensajes_de_herramienta:
            json.loads(mensaje["content"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
