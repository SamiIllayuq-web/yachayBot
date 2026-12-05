"""R5: el agente docente puede hablar con Ollama (proveedor LOCAL).

Lo que se verifica:
1. La rama `ollama` usa el endpoint NATIVO `/api/chat`, que es el unico
   que honra el bloque `options` (medido: el shim `/v1` lo ignora) y que
   acepta `tool_call_id` (medido: HTTP 200 con el ciclo completo).
2. El cuerpo lleva las mitigaciones de la repeticion y `keep_alive`.
3. El modelo por defecto es el que esta INSTALADO (`qwen2.5:3b`), no uno
   que no existe en la maquina.
4. El esquema de la herramienta NO inventa parametros: el 3b los inventa
   (3/3) con `additionalProperties: False`, y el agente rechaza cualquier
   argumento no vacio (`herramienta_invalida`).
5. El contrato NO cambia: misma herramienta, mismos codigos de error, el
   mensaje de la herramienta con `tool_call_id`.

Ejecutar: python -m unittest -v test_ollama_agente.py
"""

import json
import os
import unittest
from unittest.mock import patch

from web.agente import AgentError, ModeloHTTP


def _respuesta_falsa(mensaje, provider="ollama"):
    """Doble de respuesta con la FORMA de cada endpoint.

    Ollama (nativo) pone el mensaje en `message`; Groq y MiniMax (OpenAI)
    lo ponen en `choices[0].message`. El doble tiene que devolver la forma
    correcta: si no, el test falla con un error de parseo en vez de
    comprobar lo que importa.
    """
    if provider == "ollama":
        cuerpo = {"message": mensaje}
    else:
        cuerpo = {"choices": [{"message": mensaje}]}

    class RespuestaFalsa:
        ok = True

        def json(self):
            return cuerpo

        def raise_for_status(self):
            pass

    return RespuestaFalsa()


class CuerpoDeLaLlamada(unittest.TestCase):
    """Lo que sale por el cable hacia Ollama."""

    def _cuerpo(self, provider="ollama"):
        capturados = {}

        def post(url, json=None, headers=None, timeout=None):
            capturados["url"] = url
            capturados["body"] = json
            capturados["headers"] = headers
            return _respuesta_falsa({"content": "Borrador [ID 1]."}, provider)

        # Groq y MiniMax exigen clave; Ollama no. Se pasa la que toca.
        clave = "" if provider == "ollama" else "clave-de-prueba"
        with patch("web.agente.requests.post", side_effect=post):
            ModeloHTTP(provider=provider, key=clave)([{"role": "user", "content": "hola"}])
        return capturados

    def test_01_usa_el_endpoint_nativo(self):
        """`/api/chat`, no `/v1/chat/completions`.

        MEDIDO: el shim `/v1` ignora `options` (con `num_predict: 5`
        genero 319 tokens), asi que las mitigaciones de la repeticion no
        llegarian al modelo. El nativo las honra y acepta `tool_call_id`.
        """
        capturados = self._cuerpo()
        self.assertTrue(capturados["url"].endswith("/api/chat"), capturados["url"])
        self.assertNotIn("/v1/", capturados["url"])

    def test_02_las_mitigaciones_de_la_repeticion_llegan_al_modelo(self):
        """`options` con num_ctx, repeat_penalty y top_p.

        MEDIDO: con estas opciones el 3b no repitio ninguna frase en 4
        muestras; sin ellas degeneraba en repeticion literal.
        """
        opciones = self._cuerpo()["body"]["options"]
        self.assertGreaterEqual(opciones["num_ctx"], 8192)
        self.assertGreaterEqual(opciones["repeat_penalty"], 1.1)
        self.assertIn("top_p", opciones)
        self.assertGreater(opciones["num_predict"], 0)

    def test_03_el_modelo_queda_cargado(self):
        """`keep_alive`: cargar el modelo en VRAM cuesta ~70 s."""
        self.assertTrue(self._cuerpo()["body"]["keep_alive"])

    def test_03b_el_keep_alive_lleva_unidad_de_tiempo(self):
        """`"-1"` sin unidad hace que Ollama responda 400.

        MEDIDO: `POST /api/chat` con `keep_alive: "-1"` devuelve
        `{"error":"time: missing unit in duration \\"-1\\""}`. Con `"-1s"`
        responde 200 y el modelo se queda cargado para siempre.

        El test anterior (truthy) no lo detectaba: `"-1"` tambien es
        truthy, pero es un valor que Ollama rechaza.
        """
        keep_alive = self._cuerpo()["body"]["keep_alive"]
        self.assertRegex(
            keep_alive,
            r"^-?\d+(s|m|h)$",
            f"keep_alive={keep_alive!r} no lleva unidad de tiempo: "
            "Ollama responde 400 con 'missing unit in duration'",
        )

    def test_04_no_manda_authorization(self):
        """Ollama es local: no hay clave que se pueda equivocar."""
        self.assertNotIn("Authorization", self._cuerpo()["headers"])

    def test_05_groq_y_minimax_no_cambian(self):
        """Los otros dos proveedores siguen por su ruta de OpenAI."""
        for provider in ("groq", "minimax"):
            capturados = self._cuerpo(provider)
            self.assertTrue(
                capturados["url"].endswith("/chat/completions"), capturados["url"]
            )
            self.assertIn("Authorization", capturados["headers"])


class ModeloPorDefecto(unittest.TestCase):
    """El modelo por defecto debe EXISTIR en la maquina."""

    def test_01_el_default_es_el_modelo_instalado(self):
        """`qwen3:4b` no esta instalado: el agente fallaria al usarlo."""
        with patch.dict(os.environ, {}, clear=True):
            modelo = ModeloHTTP(provider="ollama", key="")
        self.assertEqual(modelo.model, "qwen2.5:3b")

    def test_02_el_entorno_puede_forzar_otro_modelo(self):
        with patch.dict(os.environ, {"YACHAYBOT_AGENT_MODEL": "otro:modelo"}):
            modelo = ModeloHTTP(provider="ollama", key="")
        self.assertEqual(modelo.model, "otro:modelo")


class EsquemaDeLaHerramienta(unittest.TestCase):
    """El 3b inventa parametros y el agente los rechaza.

    MEDIDO: con `additionalProperties: False` el 3b inventa
    `{"tema":"Todos"}` en 3/3; con `additionalProperties: True` inventa
    NADA en 3/3 y el ciclo de 2 rondas funciona 3/3.
    """

    def _esquema(self):
        capturados = {}

        def post(url, json=None, headers=None, timeout=None):
            capturados["body"] = json
            return _respuesta_falsa({"content": "Borrador [ID 1]."})

        with patch("web.agente.requests.post", side_effect=post):
            ModeloHTTP(provider="ollama", key="")([{"role": "user", "content": "hola"}])
        return capturados["body"]["tools"][0]["function"]

    def test_01_la_herramienta_sigue_sin_parametros_declarados(self):
        """La herramienta NO declara propiedades: no hay nada que inventar."""
        funcion = self._esquema()
        self.assertEqual(funcion["name"], "resumir_historial")
        self.assertEqual(funcion["parameters"]["properties"], {})

    def test_02_no_prohíbe_los_parametros_que_el_modelo_inventa(self):
        """Si los prohibe, el 3b los inventa igual y el ciclo se rompe."""
        funcion = self._esquema()
        self.assertTrue(
            funcion["parameters"].get("additionalProperties", True),
            "el esquema prohibe argumentos y el 3b los inventa: el agente "
            "responderia 'herramienta_invalida'",
        )


class LecturaDeLaRespuesta(unittest.TestCase):
    """Cada endpoint devuelve la respuesta donde cada uno la pone."""

    def test_01_ollama_se_lee_de_message(self):
        capturados = {}

        def post(url, json=None, headers=None, timeout=None):
            return _respuesta_falsa({"content": "Borrador [ID 1]."})

        with patch("web.agente.requests.post", side_effect=post):
            msg = ModeloHTTP(provider="ollama", key="")(
                [{"role": "user", "content": "hola"}]
            )
        self.assertEqual(msg["content"], "Borrador [ID 1].")

    def test_02_ollama_trae_los_tool_calls(self):
        """El ciclo del agente depende de leerlos: van en `message`."""

        class Respuesta:
            def json(self):
                return {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "type": "function",
                                "function": {
                                    "name": "resumir_historial",
                                    "arguments": {},
                                },
                            }
                        ],
                    }
                }

            def raise_for_status(self):
                pass

        with patch("web.agente.requests.post", return_value=Respuesta()):
            msg = ModeloHTTP(provider="ollama", key="")(
                [{"role": "user", "content": "hola"}]
            )
        self.assertEqual(msg["tool_calls"][0]["id"], "call-1")
        self.assertEqual(msg["tool_calls"][0]["function"]["arguments"], {})


class LaSolicitudAlModelo(unittest.TestCase):
    """Como se le pasan los filtros al modelo.

    MEDIDO con qwen2.5:3b: con los filtros en JSON, el modelo los COPIA a
    la llamada de la herramienta y el agente los rechaza
    (`herramienta_invalida`). En prosa, los argumentos salen vacios en 3/3.
    """

    CONFIG = {
        "solicitud": "resume la actividad de matematica de este mes",
        "tarea": "informe",
        "todo_historial": True,
        "desde": "2026-01-01",
        "hasta": "2026-12-01",
        "tema": "Todos",
        "grado": "",
        "cantidad": None,
    }

    def test_01_ollama_recibe_los_filtros_en_prosa(self):
        from web.agente import _solicitud_para_el_modelo

        texto = _solicitud_para_el_modelo(self.CONFIG, "ollama")
        self.assertNotIn("2026-01-01", texto)
        self.assertNotIn('"tema"', texto)
        self.assertIn("resume la actividad de matematica", texto)

    def test_02_groq_y_minimax_siguen_recibiendo_json(self):
        """Lo que ya funciona no se toca."""
        import json

        from web.agente import _solicitud_para_el_modelo

        for provider in ("groq", "minimax"):
            texto = _solicitud_para_el_modelo(self.CONFIG, provider)
            self.assertEqual(json.loads(texto), self.CONFIG)


class ElCicloNoCambia(unittest.TestCase):
    """El contrato del agente es el mismo con el proveedor local."""

    def test_01_el_mensaje_de_la_herramienta_lleva_tool_call_id(self):
        """El ciclo completo, con Ollama, manda `tool_call_id`."""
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
                                "function": {"name": "resumir_historial", "arguments": {}},
                            }
                        ],
                    }
                return {
                    "role": "assistant",
                    "content": "Hubo consultas [ID 1] y [ID 2].",
                }

        resumen = {
            "total": 2,
            "muestra": [{"id": 1, "pregunta": "a"}, {"id": 2, "pregunta": "b"}],
        }
        with patch.object(modulo, "leer_resumen", return_value=resumen):
            resultado = modulo.ejecutar(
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
                provider="ollama",
            )

        self.assertEqual(resultado["estado"], "borrador")
        herramientas = [
            m for ronda in enviados for m in ronda if m.get("role") == "tool"
        ]
        self.assertTrue(herramientas, "el ciclo no llamo a la herramienta")
        for mensaje in herramientas:
            self.assertEqual(mensaje["tool_call_id"], "call-123")
            json.loads(mensaje["content"])

    def test_02_un_argumento_inventado_sigue_rechazado(self):
        """El contrato no se relaja: un parametro no permitido, error."""
        from web import agente as modulo

        class ModeloQueInventa:
            def __call__(self, messages):
                return {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "resumir_historial",
                                "arguments": {"tema": "Todos"},
                            },
                        }
                    ],
                }

        with patch.object(modulo, "leer_resumen", return_value={"total": 1, "muestra": []}):
            with self.assertRaises(AgentError) as contexto:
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
                    ModeloQueInventa(),
                    provider="ollama",
                )
        self.assertEqual(contexto.exception.code, "herramienta_invalida")


if __name__ == "__main__":
    unittest.main(verbosity=2)
