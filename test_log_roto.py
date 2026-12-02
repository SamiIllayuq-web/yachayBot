"""Pruebas de que el servidor NO se cae cuando su stdout esta roto.

El sintoma que se vio en la demo: el ESP32 decia "Wake: frase ignorada"
y el log del monitor no daba ninguna pista. La causa real era otra: el
stdout del servidor apuntaba a un pipe SIN lector (lo dejo una sesion
anterior), asi que cada `print()` de `/wake` lanzaba `BrokenPipeError`.
La ruta devolvia 500 y el firmware, que solo mira el codigo HTTP,
traducía cualquier cosa que no fuera 200 como "frase ignorada".

O sea: el log del monitor MENTIA sobre el motivo. El robot si estaba
hablando con el servidor; el servidor se caia al escribir el log.

Aqui se fija que un fallo de escritura del log nunca puede tumbar una
ruta del robot. El log es un efecto secundario: perderlo no puede
convertir una deteccion correcta en un fallo.
"""

import io
import os
import unittest
import wave
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class LogRoto(unittest.TestCase):
    """Escribir en el log no puede romper la respuesta del servidor."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("YACHAYBOT_NO_DESCARGAR_VOZ", "1")
        os.environ.setdefault("YACHAYBOT_TOKEN", "")
        os.environ.setdefault("GROQ_API_KEY", "")
        import server

        cls.server = server
        cls.app = server.app
        cls.app.testing = True
        cls.cliente = cls.app.test_client()

    def _pcm(self, segundos=1.0):
        """Audio PCM de 16 kHz con un patron de voz (no silencio puro)."""
        import numpy as np

        muestras = np.zeros(int(16000 * segundos), dtype=np.int16)
        for i in range(len(muestras)):
            muestras[i] = int(8000 * ((i % 200) < 100) * 0.5)
        return muestras.tobytes()

    def test_01_wake_devuelve_200_aunque_el_log_este_roto(self):
        """`/wake` no puede devolver 500 solo porque `print` falla.

        Aqui el ASR esta simulado: lo que se prueba es que la escritura del
        log no decide el codigo de respuesta.
        """
        pcm = self._pcm()

        def print_roto(*args, **kwargs):
            raise BrokenPipeError(32, "Broken pipe")

        with patch.object(self.server, "transcribir", return_value="Yachaybot que hora es"), \
                patch.object(self.server, "contiene_wake_word", return_value=True), \
                patch("builtins.print", side_effect=print_roto):
            respuesta = self.cliente.post(
                "/wake", data=pcm, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(respuesta.get_data(as_text=True), ("1", "2"))

    def test_02_talk_devuelve_200_aunque_el_log_este_roto(self):
        """`/talk` tampoco puede depender de que el log funcione."""
        pcm = self._pcm()

        def print_roto(*args, **kwargs):
            raise BrokenPipeError(32, "Broken pipe")

        with patch.object(self.server, "transcribir", return_value="que hora es"), \
                patch.object(self.server, "sintetizar", return_value=pcm), \
                patch.object(self.server, "registrar_interaccion", return_value=1), \
                patch("builtins.print", side_effect=print_roto):
            respuesta = self.cliente.post(
                "/talk", data=pcm, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)

    def test_03_el_log_usa_una_salida_que_no_se_rompe(self):
        """El servidor escribe en su propio archivo, no en un pipe heredado.

        Si el log depende de un pipe que el shell dejo abierto, cualquier
        reinicio de la sesion que lo creo lo deja sin lector y tumba las
        rutas. El servidor debe tener su propia salida estable.
        """
        import server

        # El servidor debe exponer una forma de escribir el log que nunca
        # levante excepcion, aunque la salida estandar este rota.
        self.assertTrue(hasattr(server, "registrar_log"))

        class SalidaMuerta:
            def write(self, texto):
                raise BrokenPipeError(32, "Broken pipe")

            def flush(self):
                raise BrokenPipeError(32, "Broken pipe")

        original = server.SALIDA_LOG
        try:
            server.SALIDA_LOG = SalidaMuerta()
            server.registrar_log("[wake] prueba")
        finally:
            server.SALIDA_LOG = original

    def test_04_el_wav_de_prueba_es_valido(self):
        """Sanidad: el audio que se usa en las pruebas es WAV de verdad."""
        with wave.open(io.BytesIO(self.server.pcm_a_wav(self._pcm())), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getframerate(), 16000)

    def test_05_las_rutas_no_usan_print_directo(self):
        """El camino de `/wake` y `/talk` no puede escribir en el stdout.

        Este es el BUG REAL que se midio (ver `scripts/medir_broken_pipe.py`):
        el servidor arrancado con `&` deja el stdout apuntando a un pipe SIN
        lector, y cada `print()` lanza `BrokenPipeError` de inmediato. Con
        `print()` en el camino de la ruta, `/talk` devuelve HTTP 200 con
        **0 bytes de audio** y el robot queda mudo.

        MEDIDO: sin el fix → 0 bytes; con el fix → 75 046 bytes.

        El test es de ESTRUCTURA, no de ejecucion: no basta con que el log
        no tumbe la ruta, tiene que no existir el `print()` en el camino.
        """
        import ast
        import inspect

        import server

        # Las lineas del modulo que estan en el camino de las rutas.
        lineas_ruta = {
            "wake", "talk", "transcribir", "transcribir_wake",
            "transcribir_local", "transcribir_pregunta_local",
            "transcribir_groq", "transcribir_minimax", "pensar",
            "responder", "sintetizar", "sintetizar_en_memoria",
            "sintetizar_lento", "cargar_voz_en_memoria", "asegurar_voz",
            "asegurar_voz_quechua", "registrar_log", "guardar_interaccion",
            "responder_localmente", "buscar_respuesta_quechua_validada",
        }

        arbol = ast.parse(inspect.getsource(server))
        fonctions = {
            n.name: n for n in ast.walk(arbol)
            if isinstance(n, ast.FunctionDef)
        }
        visitadas = set()
        pendientes = list(lineas_ruta)
        while pendientes:
            nombre = pendientes.pop()
            if nombre in visitadas or nombre not in fonctions:
                continue
            visitadas.add(nombre)
            # Si llama a otra funcion del modulo, esa tambien esta en el camino.
            for llamada in ast.walk(fonctions[nombre]):
                if isinstance(llamada, ast.Call) and isinstance(llamada.func, ast.Name):
                    pendientes.append(llamada.func.id)

        # Un `print()` NO es infraccion si esta dentro de un `try` con
        # `except`: ahi el error se traga y la ruta sigue. `registrar_log`
        # tiene exactamente esa forma (es su unico `print`, como respaldo
        # cuando no hay archivo de log).
        infracciones = []
        for nombre in sorted(visitadas):
            nodo_funcion = fonctions[nombre]
            protegidos = set()
            for nodo in ast.walk(nodo_funcion):
                if isinstance(nodo, ast.Try):
                    for rama in nodo.body:
                        for hijo in ast.walk(rama):
                            protegidos.add(id(hijo))
            for nodo in ast.walk(nodo_funcion):
                if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name)):
                    continue
                if nodo.func.id != "print":
                    continue
                if id(nodo) in protegidos:
                    continue
                infracciones.append(nombre)

        self.assertEqual(
            infracciones,
            [],
            "print() en el camino de /wake o /talk: un stdout roto tumba la "
            "ruta (ver scripts/medir_broken_pipe.py)",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
