"""Pruebas de la ESCALA del audio en el STT local (R1).

El sintoma: con el audio CRUDO (float32 sin dividir), faster-whisper devuelve
basura ("y no te lo dices", "¿Qué?", "Ya te he votado") y el wake word local
NO se detecta. Con el audio escalado, transcribe bien y el wake word se
detecta.

Por que el bug existe: el docstring de `voz/asr_local.py:_a_muestras()`
justificaba el float crudo con un motivo FALSO: "faster-whisper normaliza el
audio por su cuenta". La verdad es que la division por 32768 de
`faster_whisper/audio.py:69` solo ocurre en `decode_audio()`, que NO se
ejecuta cuando se le pasa un array numpy directo a `modelo.transcribe()`.
El proyecto pasa el array. La division nunca ocurre.

Medido con el audio real (Piper, remuestreado a 16 kHz), con la cadena REAL
de decision (`detectar_nombre` con prompt + `contiene_wake_word`):

    pico  3480 (el del robot): crudo wake=False -> escalado wake=True
    pico 12000              : crudo wake=False -> escalado wake=True
    pico 32418 (Piper 100%) : crudo wake=False -> escalado wake=True

Aqui se fija el COMPORTAMIENTO, no la transcripcion exacta: el modelo puede
cambiar y el texto puede variar. Lo que no puede cambiar es que el audio
llegue al modelo en la escala que el modelo espera.
"""

import unittest

import numpy as np


class TestEscalaDelAudioLocal(unittest.TestCase):
    """El audio que llega a Whisper debe estar en la escala que espera."""

    def test_01_el_audio_llega_escalado_y_no_crudo(self):
        """El float que se pasa al modelo debe estar en [-1, 1]."""
        from voz import asr_local

        # Un PCM de 16 kHz con pico 3480: el volumen real del microfono.
        pcm = (np.array([0, 3480, -3480, 1000], dtype=np.int16)).tobytes()

        muestras = asr_local._a_muestras(pcm)

        self.assertEqual(muestras.dtype, np.float32)
        self.assertLessEqual(
            float(np.max(np.abs(muestras))),
            1.0,
            "el audio llega crudo al modelo: falta escalar",
        )

    def test_02_la_escala_es_invariante_al_volumen_del_microfono(self):
        """El ESP32 manda el audio a volumen variable: dos volumenes, una salida.

        Con normalizacion por pico, el mismo sonido a distinto volumen da
        las MISMAS muestras. Sin normalizar, no: y el ESP32 manda el audio
        mas fuerte o mas flojo cada vez.
        """
        from voz import asr_local

        # El mismo sonido (una rampa) a dos volumenes distintos.
        rampa = np.array([0, 100, 200, 300, 400, 500, 400, 300, 200, 100], dtype=np.int16)
        suave = (rampa * 0.2).astype(np.int16)
        fuerte = (rampa * 1.0).astype(np.int16)

        muestras_suave = asr_local._a_muestras(suave.tobytes())
        muestras_fuerte = asr_local._a_muestras(fuerte.tobytes())

        np.testing.assert_allclose(
            muestras_suave,
            muestras_fuerte,
            atol=1e-6,
            err_msg="el volumen del microfono cambia el audio que llega al modelo",
        )

    def test_03_el_silencio_no_revienta(self):
        """Un audio mudo no puede dividir por cero."""
        from voz import asr_local

        muestras = asr_local._a_muestras(b"\x00\x00" * 1000)

        self.assertEqual(len(muestras), 1000)
        self.assertTrue(np.all(np.isfinite(muestras)))
        self.assertEqual(float(np.max(np.abs(muestras))), 0.0)

    def test_04_la_escala_conserva_la_forma_de_la_senal(self):
        """Escalar no puede deformar la onda: solo cambiar su altura."""
        from voz import asr_local

        original = np.array([0, 1000, -2000, 3000, -4000, 5000], dtype=np.int16)
        muestras = asr_local._a_muestras(original.tobytes())

        # Mismo numero de muestras y misma forma (los signos se conservan).
        self.assertEqual(len(muestras), len(original))
        np.testing.assert_array_equal(
            np.sign(muestras), np.sign(original.astype(np.float32))
        )

    def test_05_el_docstring_no_afirma_una_falsa(self):
        """El docstring justificaba el bug con un motivo falso.

        "faster-whisper normaliza el audio por su cuenta" es FALSO para esta
        ruta: la division por 32768 solo ocurre en `decode_audio()`, que no se
        ejecuta cuando se pasa un array numpy a `modelo.transcribe()`.
        """
        from voz import asr_local

        docstring = asr_local._a_muestras.__doc__ or ""
        docstring = docstring.lower()

        self.assertNotIn(
            "normaliza el audio por su cuenta",
            docstring,
            "el docstring afirma una mentira que justificaba el bug",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
