from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from psycopg.errors import UniqueViolation

from apoyo import esquema_de_prueba
from src.configuracion import Categoria, PlazoPendiente, Retencion, ahora_utc
from src.persistencia import aplicar_migraciones, transaccion


class PersistenciaTests(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())

    def test_migracion_base_es_repetible(self):
        versiones = [
            "001_base", "002_integraciones", "003_eventos_ejecucion",
            "004_auditorias", "005_snapshots", "006_hallazgos", "007_reproducciones",
            "008_corpus", "009_recomendaciones", "010_retencion",
        ]
        self.assertEqual(aplicar_migraciones(), versiones)
        self.assertEqual(aplicar_migraciones(), [])
        with transaccion() as conexion:
            filas = conexion.execute("SELECT version FROM migraciones ORDER BY version").fetchall()
        self.assertEqual(filas, [(v,) for v in versiones])

    def test_fallo_revierte_toda_la_transaccion(self):
        with transaccion() as conexion:
            conexion.execute("CREATE TABLE datos (id integer PRIMARY KEY)")
            conexion.execute("INSERT INTO datos VALUES (1)")
        with self.assertRaises(UniqueViolation):
            with transaccion() as conexion:
                conexion.execute("INSERT INTO datos VALUES (2)")
                conexion.execute("INSERT INTO datos VALUES (1)")
        with transaccion() as conexion:
            filas = conexion.execute("SELECT id FROM datos ORDER BY id").fetchall()
        self.assertEqual(filas, [(1,)])

    def test_migracion_invalida_revierte_esquema_e_historial(self):
        with TemporaryDirectory() as directorio:
            Path(directorio, "001_base.sql").write_text(
                "CREATE TABLE transitoria (id integer PRIMARY KEY);"
                "INSERT INTO transitoria VALUES (1), (1);",
                encoding="utf-8",
            )
            with self.assertRaises(UniqueViolation):
                aplicar_migraciones(Path(directorio))
        with transaccion() as conexion:
            objetos = conexion.execute(
                "SELECT to_regclass('transitoria'), to_regclass('migraciones')"
            ).fetchone()
        self.assertEqual(objetos, (None, None))


class RetencionTests(TestCase):
    def test_reloj_utc_y_plazos_independientes(self):
        origen = datetime(2026, 12, 7, 10, tzinfo=timezone(timedelta(hours=-5)))
        instante = datetime(2026, 12, 9, 15, tzinfo=UTC)
        politica = Retencion.desde_entorno(
            {
                "HUELLADATA_RETENCION_EVIDENCIAS_DIAS": "2",
                "HUELLADATA_RETENCION_SNAPSHOTS_DIAS": "5",
                "HUELLADATA_RETENCION_LOGS_DIAS": "1",
                "HUELLADATA_RETENCION_HISTORIAL_DIAS": "9",
            },
            reloj=lambda: instante,
        )
        self.assertIs(ahora_utc().tzinfo, UTC)
        self.assertEqual(politica.vencimiento(Categoria.EVIDENCIAS, origen), instante)
        self.assertTrue(politica.vencido(Categoria.EVIDENCIAS, origen))
        self.assertTrue(politica.vencido(Categoria.LOGS, origen))
        self.assertFalse(politica.vencido(Categoria.SNAPSHOTS, origen))
        self.assertFalse(politica.vencido(Categoria.HISTORIAL, origen))

    def test_plazos_sin_aprobar_quedan_pendientes_y_se_rechazan_invalidos(self):
        politica = Retencion.desde_entorno({})
        origen = datetime(2026, 12, 7, tzinfo=UTC)
        for categoria in Categoria:
            with self.subTest(categoria=categoria), self.assertRaises(PlazoPendiente):
                politica.vencimiento(categoria, origen)
        for invalido in ("0", "-1", "abc"):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                Retencion.desde_entorno({"HUELLADATA_RETENCION_LOGS_DIAS": invalido})
