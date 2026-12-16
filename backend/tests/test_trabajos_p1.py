from dataclasses import replace
from datetime import datetime, timedelta
import json
import subprocess
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from apoyo import esquema_de_prueba
from apoyo_p1 import DATOS, ORGANIZACION, RUTA_DATOS, SOLICITUD, proceso
from src.auditoria.agente import ejecutar_trabajo
from src.auditoria.motor import Estado, Evaluacion
from src.auditoria.registro import (
    DetallesMcp, Referencia, listar_eventos, registrar_evento, registrar_resultado_mcp,
)
from src.auditoria.snapshot import IntegridadSnapshot, cargar_snapshot, guardar_evaluacion, listar_evaluaciones, sellar_snapshot
from src.auditoria.trabajos import TrabajoPerdido, aceptar_auditoria, bloquear_trabajo, cargar_auditoria, reclamar_trabajo
from src.integraciones.cliente_mcp import ClienteMcp, ErrorMcp
from src.integraciones.cobertura import AmbitoLectura, cargar_cobertura, guardar_avance
from src.persistencia import aplicar_migraciones, transaccion
from src.seguridad import ErrorAcceso, Sesion

DESDE = datetime.fromisoformat(SOLICITUD["desde"])
HASTA = datetime.fromisoformat(SOLICITUD["hasta"])


class TrabajosP1Tests(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())
        aplicar_migraciones()
        self.sesion = Sesion("auditor-sim", ORGANIZACION, "AUDITOR")

    def aceptar(self, clave="clave-p1", *, hasta=HASTA, sesion=None, fuentes=None):
        return aceptar_auditoria(
            sesion or self.sesion, clave, DESDE, hasta,
            SOLICITUD["fuentes"] if fuentes is None else fuentes,
        )

    def cobertura_fallida(self, auditoria_id, org_id=ORGANIZACION):
        return guardar_avance(
            AmbitoLectura(org_id, auditoria_id, "documental", "T-SIM-003", DESDE, HASTA),
            None, error="FUENTE_NO_DISPONIBLE",
        )

    def test_solicitud_y_trabajo_se_confirman_juntos_y_conservan_la_clave(self):
        with patch("src.auditoria.trabajos.guardar_evento_dominio", side_effect=RuntimeError("fallo sintético")):
            with self.assertRaises(RuntimeError):
                self.aceptar()
        with transaccion() as conexion:
            for tabla in ("auditorias", "trabajos_auditoria", "outbox_auditoria"):
                self.assertEqual(conexion.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0], 0)
        id_auditoria = self.aceptar()
        self.assertEqual(self.aceptar(fuentes=["documental", "crm"]), id_auditoria)
        with self.assertRaises(ErrorAcceso) as conflicto:
            self.aceptar(hasta=HASTA + timedelta(days=1))
        self.assertEqual((conflicto.exception.estado, conflicto.exception.codigo), (409, "CLAVE_REUTILIZADA"))
        with transaccion() as conexion:
            self.assertEqual(conexion.execute("SELECT count(*) FROM trabajos_auditoria").fetchone()[0], 1)
        otra = self.aceptar(sesion=Sesion("auditor-otro", "ORG-AJENA", "AUDITOR"))
        self.assertNotEqual(otra, id_auditoria)

    def test_generacion_anterior_no_puede_escribir_cobertura_snapshots_o_registro(self):
        auditoria = self.aceptar()
        anterior = reclamar_trabajo()
        cobertura = self.cobertura_fallida(auditoria)
        with transaccion() as conexion:
            conexion.execute("UPDATE trabajos_auditoria SET lease_hasta = clock_timestamp() - interval '1 second'")
        nueva = reclamar_trabajo()
        self.assertEqual(nueva.generacion, anterior.generacion + 1)
        referencia = Referencia("COBERTURA", cobertura.lectura.cobertura_id)
        with self.assertRaises(TrabajoPerdido):
            registrar_evento(anterior, "COBERTURA_PARCIAL", referencia)
        with self.assertRaises(TrabajoPerdido):
            sellar_snapshot(anterior, {"eventos": []})
        with self.assertRaises(TrabajoPerdido):
            guardar_avance(
                cobertura.lectura, None, error="TIMEOUT",
                verificar_vigencia=lambda conexion: bloquear_trabajo(conexion, anterior),
            )
        self.assertIn(
            "INTERRUMPIDO",
            [e["estado"] for e in listar_eventos(ORGANIZACION, auditoria) if e["tipo_evento"] == "TRABAJO_FINALIZADO"],
        )

    def test_registro_ordena_deduplica_y_valida_el_ambito_y_los_detalles(self):
        id_a = self.aceptar()
        id_b = self.aceptar(clave="otra")
        ajeno = self.aceptar(sesion=Sesion("otro", "ORG-AJENA", "AUDITOR"))
        trabajo = reclamar_trabajo()
        self.assertEqual(trabajo.auditoria_id, id_a)
        propio = self.cobertura_fallida(id_a)
        for cobertura_ajena in (self.cobertura_fallida(id_b), self.cobertura_fallida(ajeno, "ORG-AJENA")):
            with self.assertRaises(ValueError):
                registrar_evento(trabajo, "COBERTURA_PARCIAL", Referencia("COBERTURA", cobertura_ajena.lectura.cobertura_id))
        ref = Referencia("COBERTURA", propio.lectura.cobertura_id)
        acuse = registrar_evento(trabajo, "COBERTURA_PARCIAL", ref)
        self.assertEqual(registrar_evento(trabajo, "COBERTURA_PARCIAL", ref), acuse)
        detalles = {
            "metodo": "tools/list", "sesionId": uuid4(), "solicitudId": 1, "versionProtocolo": "2025-11-25",
        }
        for campo in ("clave", "prompt", "documento", "identificadorCrudo"):
            with self.assertRaises(ValidationError):
                DetallesMcp.model_validate({**detalles, campo: "dato-sintetico-que-no-se-registra"})
        mcp = registrar_resultado_mcp(trabajo, "OK", DetallesMcp.model_validate(detalles))
        self.assertEqual(registrar_resultado_mcp(trabajo, "OK", DetallesMcp.model_validate(detalles)), mcp)
        eventos = listar_eventos(ORGANIZACION, id_a)
        self.assertEqual([e["secuencia"] for e in eventos], [1, 2, 3])
        self.assertNotIn("dato-sintetico-que-no-se-registra", json.dumps(eventos, default=str))
        self.assertEqual(listar_eventos("ORG-AJENA", id_a), [])

    def test_snapshot_integro_resultado_unico_y_riesgo_opcional(self):
        auditoria = self.aceptar()
        trabajo = reclamar_trabajo()
        datos = {"eventos": [{"id": "A"}], "coberturas": [], "motorVersion": "1"}
        sellado = sellar_snapshot(trabajo, datos)
        self.assertEqual(sellado, sellar_snapshot(trabajo, dict(reversed(list(datos.items())))))
        with self.assertRaises(IntegridadSnapshot):
            sellar_snapshot(trabajo, {**datos, "motorVersion": "2"})
        original = Evaluacion("A", "RN-02", "1", Estado.SIN_HALLAZGO, "AUTORIZACION_APLICABLE", (), (), riesgo_preliminar="BAJO")
        sin_riesgo = replace(original, evento_id="B", riesgo_preliminar=None)
        with transaccion() as conexion:
            primera = guardar_evaluacion(conexion, trabajo, original)
            self.assertEqual(primera, guardar_evaluacion(conexion, trabajo, original))
            guardar_evaluacion(conexion, trabajo, sin_riesgo)
        filas = listar_evaluaciones(ORGANIZACION, auditoria)
        self.assertEqual([(e["evento_id"], e["riesgo_preliminar"]) for e in filas], [("A", "BAJO"), ("B", None)])
        with transaccion() as conexion:
            conexion.execute("UPDATE snapshots_auditoria SET contenido = '{}'::jsonb")
        with self.assertRaises(IntegridadSnapshot):
            cargar_snapshot(ORGANIZACION, auditoria)

    def test_crm_agota_reintentos_en_el_cursor_y_conserva_solo_la_pagina_confirmada(self):
        auditoria_id = self.aceptar()
        lectura = AmbitoLectura(ORGANIZACION, auditoria_id, "crm", "*", DESDE, HASTA)
        primer_evento = min(DATOS["eventos"], key=lambda e: (datetime.fromisoformat(e["instante"]), e["eventoId"]))
        esperados = [primer_evento["eventoId"]]
        listar_real = ClienteMcp.listar_eventos
        cursores_consultados = []
        cursor_de_segunda_pagina = None

        def listar_con_fallo(cliente, desde, hasta, *, cursor, limite):
            nonlocal cursor_de_segunda_pagina
            cursores_consultados.append(cursor)
            if cursor is None:
                pagina = listar_real(cliente, desde, hasta, cursor=cursor, limite=1)
                cursor_de_segunda_pagina = pagina.siguienteCursor
                return pagina
            raise ErrorMcp("TIMEOUT")

        pausas = (0, 0)
        with patch.object(ClienteMcp, "listar_eventos", listar_con_fallo):
            for esperado in ("REPROGRAMADO", "REPROGRAMADO", "COMPLETADA_PARCIAL"):
                trabajo = reclamar_trabajo()
                self.assertIsNotNone(trabajo)
                self.assertEqual(ejecutar_trabajo(trabajo, RUTA_DATOS, pausas=pausas), esperado)

        self.assertIsNotNone(cursor_de_segunda_pagina)
        self.assertEqual(cursores_consultados, [None] + [cursor_de_segunda_pagina] * 3)
        cobertura = cargar_cobertura(lectura)
        self.assertEqual((cobertura.estado, cobertura.error_codigo), ("PARCIAL", "TIMEOUT"))
        self.assertEqual(cobertura.cursor_confirmado, cursor_de_segunda_pagina)
        self.assertEqual((cobertura.intentos, cobertura.fallos_consecutivos), (4, 3))
        self.assertEqual([e["eventoId"] for e in cobertura.items], esperados)
        snapshot = cargar_snapshot(ORGANIZACION, auditoria_id)
        self.assertEqual([e["eventoId"] for e in snapshot.contenido["eventos"]], esperados)
        traza = listar_eventos(ORGANIZACION, auditoria_id)
        self.assertCountEqual(
            [e["tipo_evento"] for e in traza if e["origen"] == "AGENTE"
             and e["referencia_interna"]["id"] == cobertura.cobertura_id],
            ["COBERTURA_PARCIAL", "REINTENTOS_AGOTADOS"],
        )

    def test_worker_ejecuta_a_b_c_y_conserva_la_misma_referencia_de_cobertura(self):
        auditoria_id = self.aceptar()
        self.enterContext(patch.dict("os.environ", {"HUELLADATA_REINTENTOS_SEGUNDOS": "0,0"}))
        self.enterContext(proceso("src.worker", stdout=subprocess.DEVNULL))
        plazo = monotonic() + 25
        while monotonic() < plazo:
            auditoria = cargar_auditoria(ORGANIZACION, auditoria_id)
            if auditoria["estado"] in {"COMPLETADA", "COMPLETADA_PARCIAL", "FALLIDA"}:
                break
            sleep(0.2)
        self.assertEqual(auditoria["estado"], "COMPLETADA_PARCIAL")
        resultados = listar_evaluaciones(ORGANIZACION, auditoria_id)
        self.assertEqual(
            {r["evento_id"]: r["estado"] for r in resultados},
            {"EV-SIM-001": "SIN_HALLAZGO", "EV-SIM-002": "POSIBLE_INCONSISTENCIA", "EV-SIM-003": "INDETERMINADO"},
        )
        c = resultados[2]
        eventos = listar_eventos(ORGANIZACION, auditoria_id)
        self.assertEqual([e["secuencia"] for e in eventos], list(range(1, len(eventos) + 1)))
        observaciones = [e for e in eventos if e["tipo_evento"] == "COBERTURA_PARCIAL"]
        self.assertEqual(len(observaciones), 1)
        self.assertEqual(observaciones[0]["origen"], "AGENTE")
        ref = observaciones[0]["referencia_interna"]["id"]
        self.assertIn(ref, c["cobertura_ids"])
        self.assertNotIn(ref, resultados[0]["cobertura_ids"])
        self.assertNotIn(ref, resultados[1]["cobertura_ids"])
        self.assertTrue(any(e["tipo_evento"] == "REINTENTOS_AGOTADOS" for e in eventos))
        instantanea = cargar_snapshot(ORGANIZACION, auditoria_id)
        self.assertEqual(instantanea.contenido["motorVersion"], "1")
        self.assertEqual(
            instantanea.contenido["politicas"][0]["reglas"],
            [{"id_rn": "RN-02", "version": "2", "riesgo_si_inconsistencia": "MEDIO"}],
        )
        self.assertEqual(
            {e["detalles"]["herramienta"] for e in eventos if e["tipo_evento"] == "MCP_RESULTADO"
             and e["detalles"]["metodo"] == "tools/call"},
            {"listar_eventos", "consultar_historial"},
        )
        with transaccion() as conexion:
            cobertura = conexion.execute(
                "SELECT ambito, estado, fallos_consecutivos FROM coberturas WHERE cobertura_id = %s", (ref,)
            ).fetchone()
            publicados = conexion.execute(
                "SELECT tipo, payload FROM outbox_auditoria WHERE agregado_id = %s ORDER BY version_agregado",
                (auditoria_id,),
            ).fetchall()
        self.assertEqual(cobertura, ("T-SIM-003", "NO_DISPONIBLE", 3))
        self.assertEqual([p[0] for p in publicados], ["AuditoriaSolicitada", "AuditoriaFinalizada"])
        self.assertEqual(publicados[-1][1]["totalEvaluaciones"], 3)
