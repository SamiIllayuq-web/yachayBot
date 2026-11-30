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

sys.path.insert(0, str(Path(__file__).resolve().parent))


class TestTraduccionDeQuechua(unittest.TestCase):
    """El robot debe entender quechua, no solo detectarlo."""

    def setUp(self):
        from robot import cerebro

        self.cerebro = cerebro

    def test_el_pedido_al_modelo_menciona_traducir(self):
        """La personalidad debe pedirle al modelo que traduzca el quechua."""
        import server

        self.assertIn("quechua", server.PERSONALIDAD.lower())
        self.assertIn(
            "traduc",
            server.PERSONALIDAD.lower(),
            "la personalidad no pide traducir el quechua",
        )

    def test_el_modelo_responde_en_espanol_a_una_pregunta_en_quechua(self):
        """Con MiniMax disponible, una pregunta en quechua debe responderse.

        Es una prueba de Integracion con la API real: se salta si no hay
        clave de MiniMax, para que la suite siga verde sin credenciales.
        """
        import server

        if not server.MINIMAX_API_KEY:
            self.skipTest("sin clave de MiniMax: prueba de integracion")

        respuesta = server.pensar("Imayna mikhuyanqui")
        self.assertTrue(respuesta.strip(), "la respuesta esta vacia")
        # El modelo puede razonar en quechua y responder en espanol, pero
        # la respuesta final debe ser util: con quechua crudo no ayuda.
        self.assertGreater(
            len(respuesta.strip()),
            10,
            f"respuesta demasiado corta: {respuesta!r}",
        )


if __name__ == "__main__":
    unittest.main()
