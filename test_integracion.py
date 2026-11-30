"""Cinco pruebas de integracion con server.py y PostgreSQL, sin APIs externas.

Estas pruebas comprueban el camino completo de la v2: la base entregada en
SQLite se migra a PostgreSQL, el servidor arranca sobre esa base y el agente
docente lee el mismo historial que el panel.

La v1 usaba una copia de trabajo del archivo SQLite. Ahora el almacen es
PostgreSQL, asi que la comparacion se hace contra la base migrada, que es lo
que el servidor consulta de verdad.
"""
import hashlib
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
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
        cls.tmp=tempfile.TemporaryDirectory();cls.original=BASE/'datos/yachaybot.db'
        cls.hash=hashlib.sha256(cls.original.read_bytes()).hexdigest()
        # La base de la v1 es evidencia del informe: se abre solo en lectura
        # para que ninguna prueba pueda escribir en ella.
        cls.origen_solo_lectura=sqlite3.connect('file:'+str(cls.original)+'?mode=ro',uri=True)
        cls.env=patch.dict(os.environ,{'YACHAYBOT_DATA_DIR':cls.tmp.name,'YACHAYBOT_DB_URL':BD_PRUEBAS,'YACHAYBOT_DB_RO_URL':BD_PRUEBAS,'YACHAYBOT_NO_DESCARGAR_VOZ':'1','YACHAYBOT_TOKEN':'','GROQ_API_KEY':''});cls.env.start()

        # La base de pruebas se prepara antes de importar el servidor, para
        # que las URL de PostgreSQL queden resueltas en el momento del import.
        from sqlalchemy import create_engine,text
        from sqlalchemy.orm import sessionmaker
        from almacen.esquema import Base,crear_todo
        cls.motor=create_engine(BD_PRUEBAS,future=True)
        Base.metadata.drop_all(cls.motor);crear_todo(cls.motor)
        cls.Sesion=sessionmaker(bind=cls.motor,future=True)

        # Migracion real del historial de la v1: es lo que el agente debe ver.
        from scripts.migrar_sqlite_a_postgres import migrar
        cls.migracion=migrar(cls.original,BD_PRUEBAS,forzar=True)

        spec=importlib.util.spec_from_file_location('yachaybot_integracion',BASE/'server.py');cls.server=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.server)
        cls.server.app.testing=True;cls.server.app.config['AGENTE_MODELO']=ModeloSimulado();cls.client=cls.server.app.test_client()
    @classmethod
    def tearDownClass(cls):
        cls.origen_solo_lectura.close()
        cls.env.stop();cls.tmp.cleanup()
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
    def test_INT05_base_original_intacta(self):
        """La base SQLite de la v1 es evidencia: migrar no debe tocarla."""
        self.assertEqual(hashlib.sha256(self.original.read_bytes()).hexdigest(),self.hash)

if __name__=='__main__':unittest.main(verbosity=2)
