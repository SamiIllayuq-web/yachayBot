"""Pruebas de las rutas web sobre PostgreSQL.

Estas pruebas sustituyen a las de la v1, que leian de un archivo SQLite. Ahora
el panel y el agente docente leen de PostgreSQL, y estas pruebas comprueban
que los numeros observados siguen siendo los mismos.

Ejecutar: python -m unittest -v test_web.py
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from almacen.config import url_datos
from almacen.esquema import Base, crear_todo
from almacen.repositorio import RepositorioInteracciones
from web.agente import registrar_agente
from web.panel import crear_panel

BASE_DIR = Path(__file__).resolve().parent

BD_PRUEBAS = os.environ.get(
    "YACHAYBOT_DB_TEST_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test",
)

# Registros de referencia: reproducen el historial de la v1 (51 interacciones).
DATOS_REFERENCIA = [
    ("2026-08-18T09:00:00", "dame una definicion de matematica", "Matemática", 1200),
    ("2026-08-18T09:05:00", "gracias", "Conversación", 900),
    ("2026-08-18T09:10:00", "que hora es", "Información general", 800),
    ("2026-08-18T09:15:00", "ensename quechua", "Lenguas y quechua", 1500),
    ("2026-08-20T12:00:00", "como programo un robot", "Tecnología", 1100),
]

# Datos con variedad de IDIOMA, para los indicadores por idioma y por
# materia. Cada fila es (fecha, pregunta, tema, idioma).
DATOS_POR_IDIOMA = [
    ("2026-08-21T09:00:00", "hayka ruray kunan", "Matemática", "Quechua"),
    ("2026-08-21T09:05:00", "rimay qillqay", "Comunicación", "Quechua"),
    ("2026-08-21T09:10:00", "kaypi papata mikhuykunan", "Ciencias naturales", "Quechua"),
    ("2026-08-21T09:15:00", "como sumo fracciones", "Matemática", "Español"),
    ("2026-08-21T09:20:00", "que es un ecosistema", "Ciencias naturales", "Español"),
]


class ModeloSimulado:
    """Doble de prueba del modelo de lenguaje.

    Pide la herramienta y redacta un borrador citando un id real de la
    muestra, como hace el agente real.
    """

    def __init__(self):
        self.entradas = []

    def __call__(self, mensajes):
        self.entradas.append(mensajes)
        if mensajes[-1]["role"] == "tool":
            import json

            datos = json.loads(mensajes[-1]["content"])
            if not datos["muestra"]:
                return {"role": "assistant", "content": "No hay registros [ID 0]."}
            identificador = datos["muestra"][0]["id"]
            return {
                "role": "assistant",
                "content": f"Borrador de prueba: {datos['total']} consultas [ID {identificador}].",
            }
        return {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call-de-prueba",
                    "type": "function",
                    "function": {"name": "resumir_historial", "arguments": {}},
                }
            ],
        }


class PanelSobrePostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.motor = create_engine(BD_PRUEBAS, future=True)
        Base.metadata.drop_all(cls.motor)
        crear_todo(cls.motor)
        cls.Sesion = sessionmaker(bind=cls.motor, future=True)

        # El panel usa la base configurada; en las pruebas, la de pruebas.
        cls.env = patch.dict(os.environ, {"YACHAYBOT_DB_URL": BD_PRUEBAS})
        cls.env.start()

        cls.app = crear_panel()
        cls.app.testing = True
        cls.app.config["AGENTE_MODELO"] = ModeloSimulado()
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
        self.repositorio = RepositorioInteracciones(self.sesion)
        for fecha, pregunta, tema, ms in DATOS_REFERENCIA:
            self.repositorio.registrar(
                {
                    "fecha": fecha,
                    "pregunta": pregunta,
                    "pregunta_normalizada": pregunta,
                    "respuesta": "respuesta",
                    "origen_respuesta": "llm",
                    "tema": tema,
                    "idioma": "Español",
                    "estado": "Respondida",
                    "ms_total": ms,
                }
            )
        self.sesion.commit()

    def tearDown(self):
        self.sesion.close()

    # ------------------------------------------------------------------
    # Panel
    # ------------------------------------------------------------------

    def test_01_panel_responde_200(self):
        respuesta = self.cliente.get("/dashboard?dias=0")
        self.assertEqual(respuesta.status_code, 200)

    def test_01b_los_endpoints_conservan_el_nombre_de_la_v1(self):
        # Un blueprint antepondria "panel." a los endpoints y el template
        # reventaria con url_for('dashboard') al renderizar. Los nombres se
        # fijan aqui para que el fallo no vuelva a colarse.
        nombres = {regla.endpoint for regla in self.app.url_map.iter_rules()}
        for esperado in ("dashboard", "api_estadisticas", "exportar_csv"):
            self.assertIn(esperado, nombres)
        self.assertNotIn("panel.dashboard", nombres)

    def test_02_api_de_estadisticas_coincide_con_la_base(self):
        respuesta = self.cliente.get("/api/estadisticas?dias=0")
        self.assertEqual(respuesta.status_code, 200)
        total_en_base = self.repositorio.contar()
        self.assertEqual(respuesta.json["total"], total_en_base)

    def test_03_filtro_por_tema(self):
        respuesta = self.cliente.get("/api/estadisticas?dias=0&tema=Matemática")
        self.assertEqual(respuesta.json["total"], 1)

    def test_04_exportacion_incluye_el_id(self):
        respuesta = self.cliente.get("/exportar.csv?dias=0")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(b"ID", respuesta.data)
        # La cabecera incluye el identificador para permitir la trazabilidad.
        lineas = respuesta.get_data(as_text=True).splitlines()
        self.assertIn("ID", lineas[0])

    def test_05_ping_informa_el_almacen(self):
        respuesta = self.cliente.get("/ping")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("almacen", respuesta.json)
        self.assertEqual(respuesta.json["almacen"], "postgresql")

    def test_06_recientes_exponen_el_id(self):
        # El id es lo que el agente cita como [ID n]; sin el no hay trazabilidad.
        resumen = self.repositorio.recientes()
        self.assertIn("id", resumen[0])
        self.assertIsInstance(resumen[0]["id"], int)

    # ------------------------------------------------------------------
    # Agente docente sobre PostgreSQL
    # ------------------------------------------------------------------

    def test_07_agente_consulta_postgres(self):
        respuesta = self.cliente.post(
            "/api/agente", json={"solicitud": "Resume las consultas", "todo_historial": True}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json["resumen"]["total"], len(DATOS_REFERENCIA))

    def test_08_agente_filtra_por_tema(self):
        respuesta = self.cliente.post(
            "/api/agente",
            json={"solicitud": "Resume matematica", "todo_historial": True, "tema": "Matemática"},
        )
        self.assertEqual(respuesta.json["resumen"]["total"], 1)

    def test_09_agente_recibe_conteos_calculados_por_python(self):
        respuesta = self.cliente.post(
            "/api/agente", json={"solicitud": "Resume", "todo_historial": True}
        )
        por_tema = {
            fila["tema"]: fila["cantidad"]
            for fila in respuesta.json["resumen"]["por_tema"]
        }
        esperado = {
            "Conversación": 1,
            "Información general": 1,
            "Lenguas y quechua": 1,
            "Matemática": 1,
            "Tecnología": 1,
        }
        self.assertEqual(por_tema, esperado)

    def test_10_la_pagina_del_agente_sigue_disponible(self):
        self.assertEqual(self.cliente.get("/agente").status_code, 200)

    def test_11_la_raiz_muestra_el_portal(self):
        """La raiz debe abrir el portal, no devolver un 404.

        Quien abre http://127.0.0.1:8000 en el navegador no va a saber que
        la ruta buena es /dashboard. La raiz debe redirigir al panel.
        """
        respuesta = self.cliente.get("/")
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("/dashboard", respuesta.headers["Location"])

    def test_12_el_panel_avisa_cuando_el_filtro_oculta_datos(self):
        """Un panel vacio sin explicacion hace pensar que no hay historial.

        El historial de la v1 es de agosto y el filtro por defecto son 30
        dias: el panel sale vacio aunque la base tenga 51 interacciones.
        El panel debe decirlo y ofrecer ver todo el historial.
        """
        # El filtro por defecto (30 dias) deja fuera los datos de referencia.
        respuesta = self.cliente.get("/dashboard")
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.get_data(as_text=True)

        self.assertIn("Esta vista sale vacia", html)  # avisador en la pagina
        self.assertIn("dias=0", html)  # atajo para ver todo el historial

    def test_13_con_todo_el_historial_se_ven_las_filas(self):
        """Con dias=0 el panel muestra las interacciones, con su id."""
        respuesta = self.cliente.get("/dashboard?dias=0")
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.get_data(as_text=True)
        self.assertIn("dame una definicion de matematica", html)
        self.assertNotIn("Esta vista sale vacia", html)

    def test_14_el_aviso_no_aparece_cuando_si_hay_datos_en_el_periodo(self):
        """Si el periodo elegido tiene datos, no hay nada que avisar."""
        respuesta = self.cliente.get("/dashboard?dias=0&tema=Matemática")
        html = respuesta.get_data(as_text=True)
        self.assertNotIn("Esta vista sale vacia", html)

    # ------------------------------------------------------------------
    # Indicadores por idioma
    # ------------------------------------------------------------------

    def test_15_la_api_trae_el_conteo_por_idioma(self):
        """Cuantas preguntas se hicieron en quechua y cuantas en espanol.

        Es el KPI que pide el docente: de tantas preguntas, cuantas
        llegaron en quechua. El campo `idioma` ya se guardaba, pero no se
        agregaba en ningun indicador.
        """
        self._registrar_por_idioma()
        respuesta = self.cliente.get("/api/estadisticas?dias=0")
        self.assertEqual(respuesta.status_code, 200)

        por_idioma = {
            fila["idioma"]: fila["cantidad"] for fila in respuesta.json["por_idioma"]
        }
        # Los 5 datos de referencia son todos en espanol, y
        # DATOS_POR_IDIOMA anade 3 en quechua y 2 en espanol.
        self.assertEqual(por_idioma["Quechua"], 3)
        self.assertEqual(por_idioma["Español"], 7)
        # Los dos idiomas juntos son el total: no hay preguntas sin clasificar.
        self.assertEqual(sum(por_idioma.values()), respuesta.json["total"])

    def test_16_el_porcentaje_de_quechua_es_consistente(self):
        """El porcentaje de quechua sale del total, no se inventa."""
        self._registrar_por_idioma()
        respuesta = self.cliente.get("/api/estadisticas?dias=0")
        datos = respuesta.json
        total = datos["total"]
        for fila in datos["por_idioma"]:
            esperado = round(fila["cantidad"] * 100 / total, 1)
            self.assertEqual(fila["porcentaje"], esperado)

    def test_17_el_cruce_idioma_por_materia(self):
        """De cada materia, cuantas preguntas en quechua y cuantas en espanol.

        Es el segundo KPI: de tantas preguntas de una materia, cuantas
        fueron en quechua.
        """
        self._registrar_por_idioma()
        respuesta = self.cliente.get("/api/estadisticas?dias=0")
        self.assertEqual(respuesta.status_code, 200)

        cruce = {
            fila["tema"]: fila for fila in respuesta.json["por_tema_idioma"]
        }
        # Matematica: los datos de referencia traen 1 en espanol ("dame una
        # definicion de matematica") y DATOS_POR_IDIOMA anade 1 en quechua
        # y 1 mas en espanol -> 1 quechua + 2 espanol.
        matematica = cruce["Matemática"]
        self.assertEqual(matematica["por_idioma"]["Quechua"], 1)
        self.assertEqual(matematica["por_idioma"]["Español"], 2)
        self.assertEqual(matematica["cantidad"], 3)
        # Ciencias naturales: 1 en quechua + 1 en espanol.
        naturales = cruce["Ciencias naturales"]
        self.assertEqual(naturales["por_idioma"]["Quechua"], 1)
        self.assertEqual(naturales["por_idioma"]["Español"], 1)
        self.assertEqual(naturales["cantidad"], 2)
        # Comunicacion: 1 en quechua y nada en espanol.
        comunicacion = cruce["Comunicación"]
        self.assertEqual(comunicacion["por_idioma"]["Quechua"], 1)
        self.assertNotIn("Español", comunicacion["por_idioma"])

    def test_18_el_panel_muestra_los_indicadores_de_idioma(self):
        """Los KPIs tienen que verse en la pagina, no solo en la API."""
        self._registrar_por_idioma()
        respuesta = self.cliente.get("/dashboard?dias=0")
        html = respuesta.get_data(as_text=True)
        self.assertIn("Quechua", html)
        self.assertIn("preguntas en quechua", html.lower())

    def test_19_el_filtro_por_tema_no_rompe_el_conteo_por_idioma(self):
        """Filtrar por una materia cambia el conteo por idioma, no lo rompe."""
        self._registrar_por_idioma()
        respuesta = self.cliente.get("/api/estadisticas?dias=0&tema=Ciencias naturales")
        por_idioma = {
            fila["idioma"]: fila["cantidad"] for fila in respuesta.json["por_idioma"]
        }
        self.assertEqual(por_idioma, {"Quechua": 1, "Español": 1})

    def _registrar_por_idioma(self):
        """Registra los datos con variedad de idioma (para estos tests)."""
        for fecha, pregunta, tema, idioma in DATOS_POR_IDIOMA:
            self.repositorio.registrar(
                {
                    "fecha": fecha,
                    "pregunta": pregunta,
                    "pregunta_normalizada": pregunta,
                    "respuesta": "respuesta",
                    "origen_respuesta": "llm",
                    "tema": tema,
                    "idioma": idioma,
                    "estado": "Respondida",
                    "ms_total": 1000,
                }
            )
        self.sesion.commit()


if __name__ == "__main__":
    unittest.main(verbosity=2)
