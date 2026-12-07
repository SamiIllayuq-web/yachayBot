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

    def test_02_ollama_es_el_defecto_aunque_no_este_en_el_path(self):
        """El default es `ollama` siempre: no depende de `shutil.which`.

        Decision de Giordan (2026-12-07): el sistema es local por defecto. Si
        Ollama no responde, el agente da un error explicito
        (`modelo_no_disponible`) en vez de caer a la nube en silencio: caer
        sin avisar es lo que dejo al robot mudo el 12-06.
        """
        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertEqual(modelo.provider, "ollama")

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

    def test_02_el_sistema_es_local_por_defecto(self):
        """Sin variable de entorno, el agente usa Ollama.

        Decision de Giordan (2026-12-07): la nube es opcion explicita, no un
        default. Antes este test exigia que Ollama NO fuera el default
        ("la maquina de desarrollo no tiene Ollama instalado"); hoy Ollama
        esta instalado y es la ruta del robot sin internet.
        """
        from web.agente import ModeloHTTP

        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(key="k")
        self.assertEqual(modelo.provider, "ollama")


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


class TopeDeTokensYParserDelAgente(unittest.TestCase):
    """El tope de tokens debe alcanzar el razonamiento del modelo.

    MEDIDO con la API real y la base limpia (20 filas en quechua): MiniMax-M3
    usa 2324 tokens de razonamiento. Con `max_tokens=2400` la respuesta llega
    truncada (`finish_reason: length`) y SIN cerrar el bloque de razonamiento,
    asi que el parser descarta el texto entero y el agente responde 502
    "respuesta vacia" aunque la API este perfectamente bien.

    Con `max_tokens=8000` la respuesta llega con `finish_reason=stop` y el
    cierre del razonamiento presente.
    """

    def _cuerpo_enviado(self, provider):
        capturados = {}

        class RespuestaFalsa:
            def raise_for_status(self):
                pass

            def json(self):
                return {
                    "choices": [
                        {"message": {"role": "assistant", "content": "hola"}}
                    ]
                }

        def post(url, json=None, headers=None, timeout=None):
            capturados["body"] = json
            return RespuestaFalsa()

        with patch("web.agente.requests.post", side_effect=post):
            ModeloHTTP(provider=provider, key="k")([{"role": "user", "content": "hola"}])
        return capturados["body"]

    def test_01_minimax_tiene_tope_para_el_razonamiento(self):
        """El tope debe dejar respirar al razonamiento del modelo."""
        body = self._cuerpo_enviado("minimax")
        self.assertGreaterEqual(
            body["max_tokens"],
            8000,
            "el tope de tokens no alcanza para el razonamiento: la respuesta "
            "llega truncada y el agente responde 'respuesta vacia'",
        )

    def test_02_groq_tiene_tope_para_el_razonamiento(self):
        body = self._cuerpo_enviado("groq")
        self.assertGreaterEqual(body["max_completion_tokens"], 8000)

    def test_03_el_parser_sobrevive_al_cierre_raro_de_minimax(self):
        """MiniMax a veces cierra con `</mm:think>` (ancho cero).

        El parser viejo solo buscaba `</think>`: con el cierre raro, su
        segunda regla (descartar lo que quede) se comia la respuesta entera.
        """
        contenido = "<think>razonamiento</mm:think>\n\nBorrador [ID 1]."
        limpio = ModeloHTTP._limpiar_razonamiento(contenido)
        self.assertEqual(limpio, "Borrador [ID 1].")

    def test_04_sin_razonamiento_devuelve_el_texto(self):
        self.assertEqual(ModeloHTTP._limpiar_razonamiento("Borrador."), "Borrador.")

    def test_05_razonamiento_sin_cerrar_no_llega_al_docente(self):
        """Si el modelo no cierra el bloque, no se muestra nada.

        Peor que una respuesta vacia: el docente leeria el razonamiento del
        modelo en vez del borrador.
        """
        contenido = "<think>razonamiento que no se cierra y sigue"
        self.assertEqual(ModeloHTTP._limpiar_razonamiento(contenido), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
