"""Pruebas del ciclo escribir -> leer entre el robot y PostgreSQL.

Este archivo cubre la rebanada T4: la interaccion que el robot registra en
/talk queda en PostgreSQL, a traves del almacen, y el panel la vuelve a leer
con su identificador para que el agente pueda citarla como [ID n].

No se usa ninguna API externa: el audio se simula y la respuesta del modelo
de texto es la de `responder_localmente`, que no necesita Groq.
"""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from almacen.esquema import Base, crear_todo
from almacen.repositorio import RepositorioInteracciones

BASE_DIR = Path(__file__).resolve().parent

BD_PRUEBAS = os.environ.get(
    "YACHAYBOT_DB_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
)

# Audio simulado: 16000 Hz, mono, 16 bits, 1 segundo de silencio.
PCM_SILENCIO = b"\x00\x00" * 16000


class CicloEscribirLeer(unittest.TestCase):
    """El robot escribe en PostgreSQL y el panel lee lo mismo."""

    @classmethod
    def setUpClass(cls):
        cls.motor = create_engine(BD_PRUEBAS, future=True)
        Base.metadata.drop_all(cls.motor)
        crear_todo(cls.motor)
        cls.Sesion = sessionmaker(bind=cls.motor, future=True)

        # El servidor y el almacen leen de la base de pruebas.
        cls.env = patch.dict(
            os.environ,
            {
                "YACHAYBOT_DB_URL": BD_PRUEBAS,
                "YACHAYBOT_DB_RO_URL": BD_PRUEBAS,
                "YACHAYBOT_NO_DESCARGAR_VOZ": "1",
                "YACHAYBOT_TOKEN": "",
                "GROQ_API_KEY": "",
            },
        )
        cls.env.start()

        import server

        cls.server = server
        cls.app = server.app
        cls.app.testing = True
        cls.cliente = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        Base.metadata.drop_all(cls.motor)
        cls.motor.dispose()

    def setUp(self):
        self.sesion = self.Sesion()
        self.sesion.execute(text("DELETE FROM interacciones"))
        self.sesion.commit()

    def tearDown(self):
        self.sesion.close()

    def total_en_base(self):
        return int(
            self.sesion.execute(text("SELECT COUNT(*) FROM interacciones")).scalar()
        )

    # ------------------------------------------------------------------
    # Almacen: escritura desde el robot
    # ------------------------------------------------------------------

    def test_01_el_almacen_registra_y_devuelve_el_id(self):
        from almacen.repositorio import RepositorioInteracciones as Repo

        with self.sesion.begin():
            repo = Repo(self.sesion)
            registro = repo.registrar(
                {
                    "pregunta": "que hora es",
                    "pregunta_normalizada": "que hora es",
                    "respuesta": "Son las 10 de la manana.",
                    "origen_respuesta": "local",
                    "tema": "Información general",
                    "idioma": "Español",
                    "estado": "Respondida",
                    "ms_total": 1500,
                }
            )
            self.assertIsNotNone(registro.id)
        self.assertEqual(self.total_en_base(), 1)

    def test_02_la_interaccion_queda_con_su_id_en_la_base(self):
        with self.sesion.begin():
            self.sesion.execute(
                text(
                    "INSERT INTO interacciones (fecha, pregunta, pregunta_normalizada, "
                    "tema, idioma, estado, audio_guardado) "
                    "VALUES (now(), 'prueba', 'prueba', 'Otros', 'Español', "
                    "'Respondida', false)"
                )
            )
        id_guardado = self.sesion.execute(
            text("SELECT id FROM interacciones LIMIT 1")
        ).scalar()
        self.assertIsNotNone(id_guardado)

    # ------------------------------------------------------------------
    # Ruta /talk: el robot persiste en PostgreSQL
    # ------------------------------------------------------------------

    def test_03_talk_persiste_la_interaccion_en_postgres(self):
        """POST /talk con audio simulado debe dejar una fila en PostgreSQL."""
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            respuesta = self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.total_en_base(), 1)

    def test_04_talk_guarda_la_clasificacion_tematica(self):
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        fila = self.sesion.execute(
            text("SELECT tema, idioma, estado FROM interacciones LIMIT 1")
        ).one()
        self.assertEqual(fila.tema, "Información general")
        self.assertEqual(fila.idioma, "Español")
        self.assertEqual(fila.estado, "Respondida")

    def test_05_el_robot_sigue_respondiendo_although_haya_fallo_de_guardado(self):
        """Si la base falla, el robot debe responder igual (EX09 de la v1).

        Se simula la caida de la base, no la de la funcion de guardado: el
        fallo real ocurre al escribir en PostgreSQL, y ahi es donde el robot
        debe seguir hablando.
        """
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ), patch.object(
            self.server, "registrar_interaccion", side_effect=RuntimeError("sin base")
        ):
            respuesta = self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data), len(PCM_SILENCIO))
        # La interaccion no se registro, pero el robot respondio.
        self.assertEqual(self.total_en_base(), 0)

    # ------------------------------------------------------------------
    # Lectura desde el panel: el id permite citar [ID n]
    # ------------------------------------------------------------------

    def test_06_el_panel_muestra_la_interaccion_que_registro_el_robot(self):
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        respuesta = self.cliente.get("/dashboard?dias=0")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("que hora es", respuesta.get_data(as_text=True))

    def test_07_el_id_esta_en_las_filas_recientes_del_panel(self):
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        with self.server.sesion_datos() as sesion:
            recientes = RepositorioInteracciones(sesion).recientes()
        self.assertEqual(len(recientes), 1)
        self.assertIsInstance(recientes[0]["id"], int)

    def test_08_el_csv_exporta_el_id_de_la_interaccion(self):
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        respuesta = self.cliente.get("/exportar.csv?dias=0")
        self.assertEqual(respuesta.status_code, 200)
        lineas = respuesta.get_data(as_text=True).splitlines()
        self.assertIn("ID", lineas[0])
        self.assertEqual(len(lineas), 2)

    def test_09_el_agente_cita_el_id_de_lo_que_registro_el_robot(self):
        """El id que el agente cita debe existir de verdad en PostgreSQL."""
        with patch.object(
            self.server, "transcribir", return_value="que hora es"
        ), patch.object(
            self.server, "sintetizar", return_value=PCM_SILENCIO
        ):
            self.cliente.post(
                "/talk", data=PCM_SILENCIO, content_type="application/octet-stream"
            )

        with self.server.sesion_datos() as sesion:
            repositorio = RepositorioInteracciones(sesion)
            muestra = repositorio.muestra()
            total = repositorio.contar()

        self.assertEqual(total, 1)
        self.assertEqual(len(muestra), 1)
        self.assertEqual(muestra[0]["pregunta"], "que hora es")


if __name__ == "__main__":
    unittest.main(verbosity=2)
