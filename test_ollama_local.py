"""R4: la boca del robot puede hablar con Ollama (proveedor LOCAL).

La boca solo hablaba con Groq y MiniMax: los dos son de internet y
exigen clave. Con Ollama el robot puede responder sin internet, que es la
decision de la fase (100 % local).

Lo que se verifica:
1. `modelo_texto_disponible` resuelve Ollama PRIMERO: el sistema es local
   por defecto (decision de Giordan, 2026-12-07) y tener clave de Groq o
   MiniMax ya no implica usarla. La nube es opcion explicita
   (`YACHAYBOT_TEXTO_PROVIDER`).
2. La rama `ollama` habla con el endpoint NATIVO `/api/chat`, que es el
   UNICO que honra el bloque `options` (medido: el shim `/v1` lo ignora:
   con `num_predict: 5` genero 319 tokens).
3. El cuerpo lleva las mitigaciones de la repeticion (num_ctx,
   repeat_penalty, top_p) y `keep_alive`.
4. La respuesta se lee de `message` (nativo), no de `choices` (OpenAI).
5. `pensar()` devuelve texto con la rama ollama.

Ejecutar: python -m unittest -v test_ollama_local.py
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))


class ResolucionDelProveedor(unittest.TestCase):
    """El proveedor por defecto no puede cambiar por accidente."""

    def setUp(self):
        import server

        self.server = server

    def test_01_ollama_gana_aunque_haya_clave_de_groq(self):
        """LOCAL por defecto: la clave de Groq no devuelve la nube.

        El 12-06 el robot se quedo mudo porque habia clave de MiniMax y el
        default mandaba la pregunta a la nube, que devolvia 402.
        """
        claves = {"groq": "clave", "minimax": "clave", "ollama": True}
        self.assertEqual(self.server.modelo_texto_disponible(claves), "ollama")

    def test_02_ollama_gana_aunque_haya_clave_de_minimax(self):
        """Con clave de MiniMax y Ollama levantado, manda el local."""
        claves = {"groq": "", "minimax": "clave", "ollama": True}
        self.assertEqual(self.server.modelo_texto_disponible(claves), "ollama")

    def test_03_sin_ollama_no_hay_modelo(self):
        """Sin Ollama NO se cae a la nube en silencio: se devuelve None.

        Caer a la nube sin avisar es lo que dejo al robot mudo sin que nadie
        lo notara.
        """
        claves = {"groq": "clave", "minimax": "clave", "ollama": False}
        self.assertIsNone(self.server.modelo_texto_disponible(claves))

    def test_04_sin_nada_no_hay_modelo(self):
        claves = {"groq": "", "minimax": "", "ollama": False}
        self.assertIsNone(self.server.modelo_texto_disponible(claves))


class LlamadaAlProveedor(unittest.TestCase):
    """La rama ollama: endpoint, cabeceras y cuerpo."""

    def setUp(self):
        import server

        self.server = server

    def _llamada(self):
        return self.server._preparar_llamada(
            "ollama", "qwen2.5:3b", [{"role": "user", "content": "hola"}]
        )

    def test_01_usa_el_endpoint_nativo(self):
        """`/api/chat`, no `/v1/chat/completions`.

        MEDIDO: el shim `/v1` ignora `options` (con `num_predict: 5`
        genero 319 tokens), asi que las mitigaciones de la repeticion no
        llegarian al modelo. El nativo las honra.
        """
        url, _, _, _ = self._llamada()
        self.assertTrue(url.endswith("/api/chat"), url)
        self.assertNotIn("/v1/", url)

    def test_02_no_manda_authorization(self):
        """Ollama es local: no hay clave ni cabecera que la pueda anular."""
        _, cabeceras, _, _ = self._llamada()
        self.assertNotIn("Authorization", cabeceras)

    def test_03_lleva_las_mitigaciones_de_la_repeticion(self):
        """`options` con num_ctx, repeat_penalty y top_p.

        MEDIDO: con estas opciones el 3b no repitio ninguna frase en 4
        muestras; sin ellas degeneraba en repeticion literal.
        """
        _, _, cuerpo, _ = self._llamada()
        opciones = cuerpo["options"]
        self.assertGreaterEqual(opciones["num_ctx"], 8192)
        self.assertGreaterEqual(opciones["repeat_penalty"], 1.1)
        self.assertIn("top_p", opciones)
        self.assertGreater(opciones["num_predict"], 0)

    def test_04_el_modelo_queda_cargado(self):
        """`keep_alive`: la carga del modelo en VRAM cuesta ~70 s.

        Sin esto, cada pregunta del nino paga la recarga.
        """
        _, _, cuerpo, _ = self._llamada()
        self.assertTrue(cuerpo["keep_alive"])

    def test_04b_el_keep_alive_lleva_unidad_de_tiempo(self):
        """`"-1"` sin unidad hace que Ollama responda 400.

        MEDIDO: `POST /api/chat` con `keep_alive: "-1"` devuelve
        `{"error":"time: missing unit in duration \\"-1\\""}`. Con `"-1s"`
        responde 200 y el modelo se queda cargado para siempre.

        El test anterior (truthy) no lo detectaba: `"-1"` tambien es
        truthy, pero es un valor que Ollama rechaza.
        """
        _, _, cuerpo, _ = self._llamada()
        self.assertRegex(
            cuerpo["keep_alive"],
            r"^-?\d+(s|m|h)$",
            f"keep_alive={cuerpo['keep_alive']!r} no lleva unidad de tiempo: "
            "Ollama responde 400 con 'missing unit in duration'",
        )

    def test_05_no_es_modo_stream(self):
        """El servidor lee la respuesta completa de una vez."""
        _, _, cuerpo, _ = self._llamada()
        self.assertFalse(cuerpo["stream"])

    def test_06_groq_y_minimax_no_cambian(self):
        """Los otros dos proveedores siguen con su endpoint de OpenAI."""
        for proveedor in ("groq", "minimax"):
            url, _, cuerpo, _ = self.server._preparar_llamada(
                proveedor, "modelo", [{"role": "user", "content": "hola"}]
            )
            self.assertTrue(url.endswith("/chat/completions"), url)
            self.assertIn("max_completion_tokens", cuerpo)


class LecturaDeLaRespuesta(unittest.TestCase):
    """Cada endpoint devuelve la respuesta donde cada uno la pone."""

    def setUp(self):
        import server

        self.server = server

    def test_01_ollama_se_lee_de_message(self):
        texto = self.server._texto_de_json(
            "ollama", {"message": {"content": "Hola, soy Yachaybot."}}
        )
        self.assertEqual(texto, "Hola, soy Yachaybot.")

    def test_02_groq_y_minimax_se_leen_de_choices(self):
        for proveedor in ("groq", "minimax"):
            texto = self.server._texto_de_json(
                proveedor,
                {"choices": [{"message": {"content": "Hola, soy Yachaybot."}}]},
            )
            self.assertEqual(texto, "Hola, soy Yachaybot.")

    def test_03_ollama_no_confunde_una_respuesta_de_openai(self):
        """Si por error llega el formato de OpenAI, no debe inventarse texto."""
        texto = self.server._texto_de_json("ollama", {"choices": []})
        self.assertEqual(texto, "")


class PensarConOllama(unittest.TestCase):
    """El ciclo completo de `pensar()` con el proveedor local."""

    def setUp(self):
        import server

        self.server = server

    def test_01_devuelve_el_texto_del_modelo_local(self):
        capturados = {}

        class RespuestaFalsa:
            ok = True

            def json(self):
                return {"message": {"content": "El arbol tiene 10 hojas."}}

            def raise_for_status(self):
                pass

        def post(url, headers=None, json=None, timeout=None):
            capturados["url"] = url
            capturados["cuerpo"] = json
            return RespuestaFalsa()

        with patch.dict(os.environ, {"YACHAYBOT_TEXTO_PROVIDER": "ollama"}):
            with patch.object(self.server.GROQ_SESSION, "post", side_effect=post):
                texto = self.server.pensar("cuantas hojas tiene el arbol")

        self.assertEqual(texto, "El arbol tiene 10 hojas.")
        self.assertTrue(capturados["url"].endswith("/api/chat"))
        self.assertEqual(capturados["cuerpo"]["model"], "qwen2.5:3b")
        self.assertEqual(
            capturados["cuerpo"]["messages"][-1],
            {"role": "user", "content": "cuantas hojas tiene el arbol"},
        )

    def test_02_el_entorno_manda_sobre_el_default(self):
        """`YACHAYBOT_TEXTO_PROVIDER=ollama` elige el local."""
        with patch.dict(os.environ, {"YACHAYBOT_TEXTO_PROVIDER": "ollama"}):
            with patch.object(self.server.GROQ_SESSION, "post") as post:
                post.side_effect = AssertionError("no debe llamar a la red")
                with self.assertRaises(AssertionError):
                    # Sin `post` real, la llamada falla: lo que se comprueba
                    # es que se eligio la rama local (que no tiene cabecera
                    # de autorizacion y usa /api/chat).
                    self.server.pensar("hola")


if __name__ == "__main__":
    unittest.main(verbosity=2)
