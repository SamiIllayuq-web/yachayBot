"""Cinco pruebas de integracion de server.py con PostgreSQL, sin APIs externas.

Estas pruebas comprueban el camino completo de la v2: el servidor arranca
sobre la base de PostgreSQL, el panel la lee y el agente docente consulta el
mismo historial que el panel.

La v1 usaba una copia de trabajo del archivo SQLite y migraba su
historial. Desde R2 (decision de Giordan) hay UNA sola base: PostgreSQL. La
base se borra y se recrea, y sus datos son los 25 de prueba (20 en quechua
+ 5 en espanol). Esta prueba trabaja SIEMPRE contra `yachaybot_test`: la de
produccion no se toca.
"""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import text
BASE=Path(__file__).resolve().parent

BD_PRUEBAS=os.environ.get('YACHAYBOT_DB_TEST_URL','postgresql+psycopg://postgres@127.0.0.1:5432/yachaybot_test')

class ModeloSimulado:
    def __call__(self,messages):
        if messages[-1]['role']=='tool':
            data=json.loads(messages[-1]['content']);ident=data['muestra'][0]['id']
            return {'role':'assistant','content':f"Borrador de prueba: {data['total']} consultas [ID {ident}]."}
        return {'role':'assistant','tool_calls':[{'id':'call-de-prueba','type':'function','function':{'name':'resumir_historial','arguments':{}}}]}

class IntegracionServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env=patch.dict(os.environ,{'YACHAYBOT_DB_URL':BD_PRUEBAS,'YACHAYBOT_DB_RO_URL':BD_PRUEBAS,'YACHAYBOT_NO_DESCARGAR_VOZ':'1','YACHAYBOT_TOKEN':'','GROQ_API_KEY':''});cls.env.start()

        # La base de pruebas se prepara antes de importar el servidor, para
        # que las URL de PostgreSQL queden resueltas en el momento del import.
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from almacen.esquema import Base,crear_todo
        cls.motor=create_engine(BD_PRUEBAS,future=True)
        Base.metadata.drop_all(cls.motor);crear_todo(cls.motor)
        cls.Sesion=sessionmaker(bind=cls.motor,future=True)

        # Datos reales de la base limpia: es lo que el agente debe ver.
        from scripts.generar_datos_prueba import generar_registros_base_limpia
        from almacen.esquema import Interaccion
        from almacen.repositorio import RepositorioInteracciones
        from almacen.sesiones import sesion_datos
        from sqlalchemy import delete
        with sesion_datos() as sesion:
            sesion.execute(delete(Interaccion))
            repositorio=RepositorioInteracciones(sesion)
            for registro in generar_registros_base_limpia():
                repositorio.registrar(registro)
            sesion.commit()

        spec=importlib.util.spec_from_file_location('yachaybot_integracion',BASE/'server.py');cls.server=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.server)
        cls.server.app.testing=True;cls.server.app.config['AGENTE_MODELO']=ModeloSimulado();cls.client=cls.server.app.test_client()
    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        from almacen.esquema import Base
        Base.metadata.drop_all(cls.motor);cls.motor.dispose()
    def total_en_postgres(self):
        sesion=self.Sesion()
        try:return sesion.execute(text('select count(*) from interacciones')).scalar()
        finally:sesion.close()
    def test_INT01_panel_enlace(self):
        r=self.client.get('/dashboard?dias=0');self.assertEqual(r.status_code,200);self.assertIn('/agente',r.get_data(as_text=True))
    def test_INT02_pagina_agente(self):self.assertEqual(self.client.get('/agente').status_code,200)
    def test_INT03_consulta_historial(self):
        r=self.client.post('/api/agente',json={'solicitud':'Resume consultas','todo_historial':True})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json['resumen']['total'],self.total_en_postgres());self.assertTrue(r.json['traza'])
    def test_INT04_filtro_matematica(self):
        r=self.client.post('/api/agente',json={'solicitud':'Resume Matemática','todo_historial':True,'tema':'Matemática'})
        sesion=self.Sesion()
        try:n=sesion.execute(text('select count(*) from interacciones where tema=:t'),{'t':'Matemática'}).scalar()
        finally:sesion.close()
        self.assertEqual(r.status_code,200);self.assertEqual(r.json['resumen']['total'],n)
    def test_INT05_la_base_limpia_no_tiene_filas_en_otros(self):
        """La base sirve para analitica: ninguna fila cae en 'Otros'."""
        sesion=self.Sesion()
        try:n=sesion.execute(text("select count(*) from interacciones where tema='Otros'")).scalar()
        finally:sesion.close()
        self.assertEqual(n,0)

if __name__=='__main__':unittest.main(verbosity=2)
