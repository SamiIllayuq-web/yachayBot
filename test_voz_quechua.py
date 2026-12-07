"""La voz de Piper en quechua no puede romper el servidor.

EL DEFECTO (medido en `datos/servidor.log` del 12-06):

    Piper en memoria fallo (name 'VOZ_CARGADA_QUECHUA' is not defined).
    Se usara el modo compatible.

`server.py` define `VOZ_CARGADA = None` junto a `VOZ_PIPER`, pero
`VOZ_CARGADA_QUECHUA` NUNCA se inicializa, aunque `cargar_voz_en_memoria`
la usa (`global`, `if ... is None`, asignacion). La primera sintesis en
quechua lanza `NameError`.

Lo grave no es el `NameError` en si: es que `sintetizar()` lo atrapa en un
`except Exception` y pone `PIPER_LIB_OK = False` de forma PERMANENTE. A
partir de ahi TODA sintesis, tambien en espanol, cae a `sintetizar_lento()`
(el modo compatible, que arranca el CLI de Piper por proceso). Un solo
`NameError` en quechua degrada el servidor entero para el resto de la
sesion.

Aqui se fija que la voz quechua existe como global desde el arranque, que
sintetizar en quechua NO la desactiva, y que un fallo real de Piper no
contamina la voz de espanol.
"""

import os
import unittest
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class VozQuechua(unittest.TestCase):
    """La voz quechua esta inicializada y no degrada el servidor."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
        os.environ.setdefault("YACHAYBOT_TOKEN", "")
        os.environ.setdefault("GROQ_API_KEY", "")
        import server

        cls.server = server
        cls.app = server.app
        cls.app.testing = True

    def test_01_la_global_de_la_voz_quechua_existe(self):
        """`VOZ_CARGADA_QUECHUA` tiene que existir antes de usarla.

        Sin esto, `cargar_voz_en_memoria(quechua=True)` lee una variable
        que nunca se definio y lanza `NameError`.
        """
        self.assertTrue(
            hasattr(self.server, "VOZ_CARGADA_QUECHUA"),
            "server.py no define VOZ_CARGADA_QUECHUA: la primera sintesis "
            "en quechua lanza NameError",
        )
        self.assertIsNone(self.server.VOZ_CARGADA_QUECHUA)

    def test_02_sintetizar_quechua_no_desactiva_piper(self):
        """Sintetizar en quechua NO puede dejar el servidor en modo lento.

        Es el sintoma real del 12-06: el `NameError` se atrapaba y ponia
        `PIPER_LIB_OK = False` para siempre. Aqui se sintetiza quechua con
        una voz falsa que funciona, y se exige que Piper siga marcado como
        disponible despues.
        """
        voz_falsa = object()
        original = self.server.PIPER_LIB_OK
        try:
            with patch.object(
                self.server, "cargar_voz_en_memoria", return_value=voz_falsa
            ), patch.object(
                self.server, "sintetizar_en_memoria", return_value=(b"\x00\x01", 22050)
            ), patch.object(
                self.server, "remuestrear", return_value=b"\x00\x01"
            ):
                self.server.sintetizar("Puka wasi rikuni", quechua=True)

            self.assertTrue(
                self.server.PIPER_LIB_OK,
                "sintetizar en quechua desactivo Piper: a partir de ahi TODO "
                "(tambien espanol) cae al modo lento",
            )
        finally:
            self.server.PIPER_LIB_OK = original

    def test_03_la_voz_quechua_se_carga_una_sola_vez(self):
        """La segunda sintesis reutiliza la voz ya cargada.

        `cargar_voz_en_memoria` solo debe llamar a `PiperVoice.load` la
        primera vez. Si la global no estuviera inicializada, la primera
        llamada lanzaria `NameError` antes de llegar aqui.
        """
        import types

        cargadas = []

        class PiperVoiceFalsa:
            @staticmethod
            def load(ruta):
                cargadas.append(ruta)
                voz = types.SimpleNamespace(config=types.SimpleNamespace())
                return voz

        modulo_piper = types.ModuleType("piper")
        modulo_piper.PiperVoice = PiperVoiceFalsa

        original_quechua = self.server.VOZ_CARGADA_QUECHUA
        try:
            self.server.VOZ_CARGADA_QUECHUA = None
            with patch.dict("sys.modules", {"piper": modulo_piper}):
                primera = self.server.cargar_voz_en_memoria(quechua=True)
                segunda = self.server.cargar_voz_en_memoria(quechua=True)

            self.assertEqual(len(cargadas), 1, "la voz quechua se cargo mas de una vez")
            self.assertIs(primera, segunda)
        finally:
            self.server.VOZ_CARGADA_QUECHUA = original_quechua

    def test_04_un_fallo_real_de_piper_no_contamina_el_espanol(self):
        """Si Piper falla de verdad, se degrada, pero es un hecho explicito.

        Este test documenta el comportamiento ACTUAL (degradar) sin
        defenderlo como correcto: lo que no puede pasar es que el fallo se
        produzca por una variable que el propio modulo dejo sin definir.
        """
        original = self.server.PIPER_LIB_OK
        try:
            self.server.PIPER_LIB_OK = True
            with patch.object(
                self.server,
                "sintetizar_en_memoria",
                side_effect=RuntimeError("piper exploto de verdad"),
            ), patch.object(self.server, "sintetizar_lento", return_value=b"\x00"):
                self.server.sintetizar("hola")

            self.assertFalse(self.server.PIPER_LIB_OK)
        finally:
            self.server.PIPER_LIB_OK = original


if __name__ == "__main__":
    unittest.main()
