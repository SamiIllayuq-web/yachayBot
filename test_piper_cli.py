"""El ejecutable de Piper que se usa es el del venv, no el del sistema.

QUE SE ROMPIA
`comando_piper()` usaba `shutil.which("piper")`, que en esta maquina
devuelve `/usr/bin/piper`: un CLI DISTINTO (el de piper-tts del sistema),
que NO acepta la opcion `-m` y falla con "Unknown option -m". Como el
proceso devuelve codigo de error, `sintetizar_lento()` lanza RuntimeError
y la voz del robot se cae.

MEDIDO: `.venv/bin/piper` es el que si acepta `-m MODEL`; `/usr/bin/piper`
solo acepta `--model`. Por eso la suite pasaba antes: el camino rapido
(piper en memoria) no pasa por el CLI, y el lento solo se usa cuando el
rapido falla.

EL FIX
Se prefiere SIEMPRE el ejecutable del venv (o el modulo con
`sys.executable -m piper`), que es el que esta instalado junto al
proyecto y con el que se instalo la voz. El del sistema solo se usa si el
del venv no existe.
"""

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))


class TestComandoDePiper(unittest.TestCase):
    """El comando que se ejecuta debe ser el del venv."""

    def setUp(self):
        import server

        self.server = server

    def test_01_el_viene_por_defecto_del_venv(self):
        """El primer comando debe ser el piper del venv (o `python -m piper`)."""
        comando = self.server.comando_piper("modelo.onnx", "salida.wav")

        ejecutable = comando[0]
        es_venv = "venv" in ejecutable
        es_modulo = comando[1:3] == ["-m", "piper"]
        self.assertTrue(
            es_venv or es_modulo,
            f"se usaria el piper equivocado: {comando}",
        )

    def test_02_no_usa_el_piper_del_sistema(self):
        """`/usr/bin/piper` es otro CLI y no acepta `-m`."""
        comando = self.server.comando_piper("modelo.onnx", "salida.wav")
        ejecutable = comando[0]
        self.assertNotEqual(
            ejecutable, "/usr/bin/piper",
            "el piper del sistema no acepta -m: falla con 'Unknown option -m'",
        )

    def test_03_el_comando_real_funciona(self):
        """El comando se ejecuta de verdad: no basta con que tenga forma."""
        piper_venv = RAIZ / ".venv" / "bin" / "piper"
        if not piper_venv.exists():
            self.skipTest("sin el piper del venv")

        comando = self.server.comando_piper(
            str(self.server.VOZ_PIPER), "/tmp/test_comando_piper.wav"
        )
        proceso = subprocess.run(
            comando,
            input="hola".encode("utf-8"),
            capture_output=True,
            timeout=120,
        )
        self.assertEqual(
            proceso.returncode,
            0,
            f"el comando fallo: {proceso.stderr.decode('utf-8', 'ignore')[:300]}",
        )
        self.assertTrue(
            os.path.exists("/tmp/test_comando_piper.wav"),
            "no se genero el wav",
        )


if __name__ == "__main__":
    unittest.main()
