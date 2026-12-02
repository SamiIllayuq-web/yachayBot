"""Corte vertical 1 (parte 2): el robot entiende quechua.

Medido hoy: con la referencia CORREGIDA (verificada contra Wiktionary y el
corpus oficial del MINEDU), el modelo de texto traduce quechua -> espanol
con media 0,559 frente a 0,287 del control sin traducir.

El pipeline queda:
  quechua -> [traducir] -> espanol -> [responder] -> espanol (voz Piper)

La traduccion NO es un pasos aparte del LLM: se hace en la MISMA llamada que
responde, porque una llamada extra suma latencia a cada respuesta del
nino. Por eso el prompt pide: si la pregunta esta en espanol, responder
directamente; si esta en quechua, traducir mentalmente y responder.

Ver el detalle de la medicion en `docs/PLAN_RAG_QUECHUA.md` §0.12 y en
`scripts_medir_plan_b_final.py`.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))


class TestTraduccionDeQuechua(unittest.TestCase):
    """El robot debe entender quechua, no solo detectarlo."""

    def setUp(self):
        from robot import cerebro

        self.cerebro = cerebro

    def test_el_pedido_al_modelo_menciona_quechua(self):
        """La personalidad le pide al modelo que responda en quechua.

        DECISION de Giordan (2026-12-01): antes la personalidad pedia
        "traducela mentalmente al espanol" porque Piper NO tenia voz
        quechua. MEDIDO: eso era FALSO — con el motor de fonemas de
        espeak-ng en `qu` la misma voz de espanol sintetiza quechua (IPA y
        audio medidos distintos del espanol). Como ahora hay voz quechua,
        la respuesta va en quechua y la voz quechua.
        """
        import server

        self.assertIn("quechua", server.PERSONALIDAD.lower())
        self.assertIn(
            "responde en quechua",
            server.PERSONALIDAD.lower(),
            "la personalidad no pide responder en quechua",
        )

    def test_el_pedido_al_modelo_no_pide_traducir(self):
        """Ya no se pide traducir: se responde directo en quechua."""
        import server

        self.assertNotIn(
            "traduc",
            server.PERSONALIDAD.lower(),
            "la personalidad sigue pidiendo traducir al espanol",
        )

    def test_el_modelo_responde_a_una_pregunta_en_quechua(self):
        """Con MiniMax disponible, una pregunta en quechua debe responderse.

        Es una prueba de Integracion con la API real: se salta si no hay
        clave de MiniMax, para que la suite siga verde sin credenciales.

        DECISION de Giordan (2026-12-01): la respuesta va en quechua (ya
        hay voz quechua en Piper). El test no obliga a que sea en un
        idioma u otro: lo que exige es que la respuesta sea util, que es
        lo que le sirve al nino.
        """
        import server

        if not server.MINIMAX_API_KEY:
            self.skipTest("sin clave de MiniMax: prueba de integracion")

        respuesta = server.pensar("Imayna mikhuyanqui")
        self.assertTrue(respuesta.strip(), "la respuesta esta vacia")
        self.assertGreater(
            len(respuesta.strip()),
            10,
            f"respuesta demasiado corta: {respuesta!r}",
        )

    def test_el_robot_responde_en_quechua_a_una_pregunta_en_quechua(self):
        """El pipeline completo: pregunta quechua → origen "quechua".

        El origen es lo que decide la VOZ (la voz quechua en vez de la
        de espanol). Antes `responder` devolvia siempre "llm" y la voz
        quechua no se usaba nunca.
        """
        import server

        with patch.object(server, "detectar_idioma", return_value="Quechua"):
            with patch.object(server, "pensar", return_value="Kaypi papata mikhuykunan."):
                texto, origen = server.responder("Kaypi papata mikhuykunan")
        self.assertEqual(origen, "quechua")
        self.assertTrue(texto)


if __name__ == "__main__":
    unittest.main()
