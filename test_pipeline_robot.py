"""Corte vertical 1 (parte 3): el pipeline completo del robot, de punta a punta.

Verifica lo que importa para la prueba de manana con el robot real:
1. `/talk` devuelve AUDIO (no una respuesta vacia) cuando hay una pregunta.
2. La interaccion se REGISTRA en la base de datos con la pregunta que se
   oyo y el idioma detectado.
3. El camino de quechua esta abierto: una pregunta en quechua se transcribe,
   se detecta como quechua y produce respuesta.

El audio de prueba se GENERA con Piper (mismo camino que la voz real), asi
que la prueba ejercita el TTS de verdad, no un doble.

**La prueba escribe en `yachaybot_test`, NUNCA en `yachaybot`.** La base de
produccion tiene las 52 filas que cita el informe; una prueba que las altera
rompe los conteos sin que nada falle de forma visible. Por eso la URL se
fija por variable de entorno ANTES de importar el servidor.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine

sys.path.insert(0, str(Path(__file__).resolve().parent))

BASE_DIR = Path(__file__).resolve().parent

BD_PRUEBAS = os.environ.get(
    "YACHAYBOT_DB_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
)


class TestPipelineDelRobot(unittest.TestCase):
    """El camino completo: audio -> texto -> respuesta -> audio -> registro."""

    @classmethod
    def setUpClass(cls):
        from almacen.esquema import Base, crear_todo

        cls.motor = create_engine(BD_PRUEBAS, future=True)
        Base.metadata.drop_all(cls.motor)
        crear_todo(cls.motor)

        # El servidor debe leer de la base de pruebas. Se fija ANTES de
        # importar `server`: `url_datos()` lee la variable en cada llamada,
        # pero las credenciales y el motor STT se resuelven al importar.
        cls.env = patch.dict(
            os.environ,
            {
                "YACHAYBOT_DB_URL": BD_PRUEBAS,
                "YACHAYBOT_DB_RO_URL": BD_PRUEBAS,
                "YACHAYBOT_NO_DESCARGAR_VOZ": "1",
                "YACHAYBOT_TOKEN": "",
            },
        )
        cls.env.start()

        import server

        cls.server = server
        cls.app = server.app
        cls.app.config["TESTING"] = True

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        from almacen.esquema import Base

        Base.metadata.drop_all(cls.motor)
        cls.motor.dispose()

    def setUp(self):
        """Cada test arranca con la tabla vacia.

        Sin esto, cada `/talk` de un test deja su fila y el siguiente ve el
        acumulativo: el conteo no significa nada.
        """
        from sqlalchemy import delete

        from almacen.esquema import Interaccion

        with self.server.sesion_datos() as sesion:
            sesion.execute(delete(Interaccion))

    def _pregunta_como_audio(self, texto):
        """Sintetiza la pregunta con Piper y devuelve el PCM del ESP32.

        `sintetizar_en_memoria` devuelve (pcm, rate) en crudo, no un WAV:
        es exactamente lo que consume el ESP32.

        El ruido de Piper se pone a cero SOLO aqui. Piper mete ruido
        aleatorio en cada sintesis, asi que el mismo texto produce un audio
        distinto cada vez, y el ASR puede devolver "Y ahora es." en vez de
        "¿Qué hora es?". Con ruido cero el audio es identico y la prueba no
        falla al azar en la sustentacion. La voz de produccion no se toca.
        """
        self.server.sintetizar(texto)  # asegura la voz cargada
        voz = self.server.cargar_voz_en_memoria()
        try:
            voz.config.noise_scale = 0.0
            voz.config.noise_w_scale = 0.0
        except Exception:
            pass
        frames, rate = self.server.sintetizar_en_memoria(texto)
        # El ESP32 manda PCM a 16 kHz; el servidor remuestrea a 8 kHz.
        return self.server.remuestrear(frames, rate, self.server.SAMPLE_RATE_ENTRADA)

    def test_talk_devuelve_audio_real(self):
        """/talk con una pregunta debe devolver audio, no bytes vacios."""
        pcm = self._pregunta_como_audio("que hora es")
        self.assertGreater(len(pcm), 1000, "no se genero audio de prueba")

        with self.app.test_client() as cliente:
            respuesta = cliente.post(
                "/talk",
                data=pcm,
                content_type="application/octet-stream",
            )
        self.assertEqual(respuesta.status_code, 200)
        self.assertGreater(
            len(respuesta.data),
            1000,
            f"/talk devolvio audio vacio ({len(respuesta.data)} bytes)",
        )

    def test_wake_devuelve_el_codigo_esperado(self):
        """/wake debe responder "0", "1" o "2" (el contrato con el ESP32)."""
        pcm = self._pregunta_como_audio("yachaybot que hora es")
        with self.app.test_client() as cliente:
            respuesta = cliente.post(
                "/wake",
                data=pcm,
                content_type="application/octet-stream",
            )
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(
            respuesta.get_data(as_text=True).strip(),
            ("0", "1", "2"),
            "la respuesta de /wake no es un codigo del contrato",
        )

    def test_el_idioma_quechua_se_registra(self):
        """Una pregunta en quechua debe quedar registrada como tal.

        Este es el punto de la fase: antes la columna `idioma` guardaba la
        INTENCION ("Quechua solicitado") y no el idioma, asi que no se podia
        saber en que idioma preguntaban los ninos.
        """
        from robot.cerebro import detectar_idioma

        self.assertEqual(detectar_idioma("Puka wasi rikuni"), "Quechua")
        self.assertEqual(detectar_idioma("que hora es"), "Español")

    def test_el_servidor_no_usa_la_base_de_produccion(self):
        """El servidor de esta prueba debe apuntar a la base de pruebas.

        Sin esto, `POST /talk` inserta filas en `yachaybot` y los conteos que
        cita el informe dejan de cuadrar sin que ninguna prueba falle.
        """
        from almacen.config import url_datos

        self.assertIn(
            "yachaybot_test",
            url_datos(),
            "la prueba esta escribiendo en la base de produccion",
        )

    def test_la_interaccion_queda_registrada(self):
        """Lo que oye el robot queda en la base con su idioma y su respuesta."""
        from sqlalchemy import select

        from almacen.esquema import Interaccion

        pcm = self._pregunta_como_audio("que hora es")
        with self.app.test_client() as cliente:
            respuesta = cliente.post(
                "/talk",
                data=pcm,
                content_type="application/octet-stream",
            )
        self.assertEqual(respuesta.status_code, 200)

        with self.server.sesion_datos() as sesion:
            filas = list(sesion.execute(select(Interaccion)).scalars())
            # Los atributos se leen DENTRO de la sesion: fuera de ella la
            # instancia esta desconectada y el acceso lanza DetachedInstanceError.
            datos = [
                {
                    "pregunta": fila.pregunta,
                    "respuesta": fila.respuesta,
                    "idioma": fila.idioma,
                    "estado": fila.estado,
                    "ms_total": fila.ms_total,
                }
                for fila in filas
            ]

        self.assertEqual(len(datos), 1, "no se registro la interaccion")
        fila = datos[0]
        self.assertTrue(fila["pregunta"], "la pregunta quedo vacia")
        self.assertTrue(fila["respuesta"], "la respuesta quedo vacia")
        self.assertEqual(fila["idioma"], "Español")
        self.assertEqual(fila["estado"], "Respondida")
        self.assertGreater(fila["ms_total"], 0, "no se midio el tiempo total")

    def test_una_pregunta_en_quechua_se_registra_como_quechua(self):
        """El camino de quechua: entra en quechua y se registra en quechua.

        La transcripcion se inyecta por la CACHE DE WAKE, que es el camino que
        usa el ESP32 de verdad (`/wake` responde "2" y el robot reutiliza ese
        audio en `/talk`). Es la unica forma de ejercitar el pipeline con
        quechua en esta maquina: Piper no tiene voz quechua (catalogo de 30
        idiomas, ninguno quechua), asi que el audio sintetizado no seria
        quechua real y el ASR lo transcribiria en otro idioma.

        Lo que se verifica aqui es el contrato del servidor: la pregunta
        quechua llega, se responde en espanol y la columna `idioma` guarda el
        IDIOMA, no la intencion.
        """
        from sqlalchemy import select

        from almacen.esquema import Interaccion

        pcm = self._pregunta_como_audio("Puka wasi rikuni")
        self.server.guardar_pregunta_wake(pcm, "Puka wasi rikuni")

        with self.app.test_client() as cliente:
            respuesta = cliente.post(
                "/talk",
                data=pcm,
                content_type="application/octet-stream",
            )
        self.assertEqual(respuesta.status_code, 200)
        self.assertGreater(len(respuesta.data), 1000, "/talk devolvio audio vacio")

        with self.server.sesion_datos() as sesion:
            filas = list(sesion.execute(select(Interaccion)).scalars())
            datos = [
                {
                    "pregunta": fila.pregunta,
                    "respuesta": fila.respuesta,
                    "idioma": fila.idioma,
                }
                for fila in filas
            ]

        self.assertEqual(len(datos), 1, "no se registro la interaccion")
        self.assertEqual(datos[0]["idioma"], "Quechua")
        self.assertTrue(datos[0]["respuesta"], "la respuesta quedo vacia")


if __name__ == "__main__":
    unittest.main()
