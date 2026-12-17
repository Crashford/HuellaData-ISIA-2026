from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from apoyo_p1 import ORGANIZACION, RUTA_DATOS, PruebaAuditoriaP1, SOLICITUD
from src.integraciones.cliente_mcp import ClienteMcp
from src.persistencia import transaccion
from src.seguridad import Sesion, crear_sesion


class ContratoAuditoriaP1Tests(PruebaAuditoriaP1):
    def test_misma_clave_y_solicitud_canonica_conservan_la_referencia(self):
        auditoria_id = self.aceptar()
        with transaccion() as conexion:
            self.assertEqual(conexion.execute(
                "SELECT auditoria_id FROM trabajos_auditoria WHERE org_id = %s AND auditoria_id = %s",
                (ORGANIZACION, auditoria_id),
            ).fetchone(), (auditoria_id,))
        equivalente = {
            **SOLICITUD,
            "desde": "2026-10-31T19:00:00-05:00",
            "fuentes": list(reversed(SOLICITUD["fuentes"])),
        }
        self.assertEqual(self.aceptar(solicitud=equivalente), auditoria_id)
        self.assertEqual(self.aceptar(), auditoria_id)
        with transaccion() as conexion:
            self.assertEqual(conexion.execute(
                "SELECT auditoria_id FROM trabajos_auditoria WHERE org_id = %s", (ORGANIZACION,),
            ).fetchall(), [(auditoria_id,)])
        pendiente = self.consultar(f"/auditorias/{auditoria_id}")
        self.assertEqual(pendiente["auditoriaId"], auditoria_id)
        self.assertEqual(pendiente["estado"], "PENDIENTE")
        self.assertEqual(pendiente["evaluaciones"], [])

    def test_clave_reutilizada_con_otro_intervalo_devuelve_409(self):
        self.aceptar()
        respuesta = self.solicitar(solicitud={**SOLICITUD, "hasta": "2026-11-03T00:00:00Z"})
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()["codigo"], "CLAVE_REUTILIZADA")

    def test_solicitud_invalida_no_crea_auditoria_ni_trabajo(self):
        casos = (
            ({**SOLICITUD, "hasta": SOLICITUD["desde"]}, "SOLICITUD_INVALIDA"),
            ({**SOLICITUD, "fuentes": "CRM"}, "ENTRADA_INVALIDA"),
        )
        for solicitud, codigo in casos:
            with self.subTest(codigo=codigo):
                respuesta = self.solicitar(solicitud=solicitud)
                self.assertEqual(respuesta.status_code, 422, respuesta.text)
                self.assertEqual(respuesta.json()["codigo"], codigo)
                with transaccion() as conexion:
                    self.assertEqual(conexion.execute("SELECT count(*) FROM auditorias").fetchone(), (0,))
                    self.assertEqual(conexion.execute("SELECT count(*) FROM trabajos_auditoria").fetchone(), (0,))
        auditoria_id = self.aceptar()
        with transaccion() as conexion:
            self.assertEqual(conexion.execute("SELECT auditoria_id FROM auditorias").fetchall(), [(auditoria_id,)])
            self.assertEqual(conexion.execute("SELECT auditoria_id FROM trabajos_auditoria").fetchall(), [(auditoria_id,)])

    def test_aceptacion_exige_sesion_y_rol_de_auditor(self):
        respuestas = [
            self.cliente.post(
                "/auditorias", json=SOLICITUD,
                headers={**credencial, "Idempotency-Key": "acceso-p1"},
            ).status_code
            for credencial in ({}, self.lector)
        ]
        self.assertEqual(respuestas, [401, 403])

    def test_trazas_ordenadas_de_la_misma_auditoria_con_resultados_mcp(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        ruta = f"/auditorias/{auditoria_id}/trazas"
        eventos = self.consultar(ruta, etapa="P1")["eventos"]
        secuencias = [evento["secuencia"] for evento in eventos]
        self.assertEqual(secuencias, sorted(set(secuencias)))
        primera = self.consultar(ruta, etapa="P1", origen="BACKEND", limite=2)
        segunda = self.consultar(ruta, etapa="P1", origen="BACKEND", limite=2, cursor=primera["siguienteCursor"])
        self.assertEqual(
            primera["eventos"] + segunda["eventos"],
            [evento for evento in eventos if evento["origen"] == "BACKEND"][:4],
        )
        self.assertTrue(all(e["auditoria_id"] == auditoria_id and e["etapa"] == "P1" for e in eventos))
        for evento in eventos:
            self.assertTrue(evento["evento_id"])
            self.assertTrue(evento["ejecucion_id"])
            self.assertTrue(evento["estado"])
            self.assertEqual(datetime.fromisoformat(evento["fecha_hora"]).utcoffset(), UTC.utcoffset(None))
        hitos = {e["tipo_evento"] for e in eventos if e["origen"] == "BACKEND"}
        self.assertLessEqual(
            {"TRABAJO_INICIADO", "MCP_RESULTADO", "SNAPSHOT_SELLADO", "MOTOR_EJECUTADO", "TRABAJO_FINALIZADO"},
            hitos,
        )
        mcp = [e["detalles"] for e in eventos if e["tipo_evento"] == "MCP_RESULTADO"]
        self.assertTrue(any(d["metodo"] == "tools/list" for d in mcp))
        herramientas = {d["herramienta"] for d in mcp if d["metodo"] == "tools/call"}
        self.assertEqual(herramientas, {"listar_eventos", "consultar_historial"})
        for detalles in mcp:
            self.assertTrue(detalles["sesionId"])
            self.assertIsNotNone(detalles["solicitudId"])
            self.assertEqual(detalles["versionProtocolo"], "2025-11-25")

    def test_cierre_de_b_requiere_auditor_motivo_y_evidencia(self):
        directorio = Path(self.enterContext(TemporaryDirectory()))
        fuente = directorio / RUTA_DATOS.name
        fuente.write_bytes(RUTA_DATOS.read_bytes())
        self.enterContext(patch.dict("os.environ", {"HUELLADATA_FUENTES_SINTETICAS": str(fuente)}))
        auditoria_id, auditoria = self.ejecutar_auditoria(ruta_fuentes=fuente)
        evaluacion_b = next(
            e for e in auditoria["evaluaciones"] if e["eventoId"] == "EV-SIM-002" and e["idRN"] == "RN-02"
        )
        hallazgos = self.esperar(
            lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"],
            lambda filas: any(h["evaluacionId"] == evaluacion_b["evaluacionId"] for h in filas),
        )
        b = next(h for h in hallazgos if h["evaluacionId"] == evaluacion_b["evaluacionId"])
        self.assertTrue(evaluacion_b["evidenciaIds"])
        cierre = {
            "versionEsperada": b["version"],
            "decision": "CERRAR",
            "motivo": "Se revisó la autorización sintética de facturación frente al envío publicitario.",
            "evidenciaIds": evaluacion_b["evidenciaIds"],
        }
        ruta = f"/hallazgos/{b['hallazgoId']}/revisiones"
        self.assertEqual(self.cliente.post(ruta, json=cierre, headers=self.lector).status_code, 403)
        for incompleto in ({**cierre, "motivo": ""}, {**cierre, "evidenciaIds": []}):
            self.assertEqual(self.cliente.post(ruta, json=incompleto, headers=self.auditor).status_code, 422)
        contenido_antes = fuente.read_bytes()
        modificacion_antes = fuente.stat().st_mtime_ns
        # Toda llamada MCP cruza el transporte stdio antes de que el servidor pueda denegar una escritura.
        with patch.object(ClienteMcp, "_enviar", autospec=True,
                          side_effect=AssertionError("El cierre humano no debe enviar mensajes MCP")) as enviar:
            respuesta = self.cliente.post(ruta, json=cierre, headers=self.auditor)
            enviar.assert_not_called()
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(fuente.read_bytes(), contenido_antes)
        self.assertEqual(fuente.stat().st_mtime_ns, modificacion_antes)

        historial = self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        b_cerrado = next(h for h in historial if h["hallazgoId"] == b["hallazgoId"])
        self.assertEqual(b_cerrado["estado"], "CERRADO")
        self.assertGreater(b_cerrado["version"], b["version"])
        revisiones = [r for r in b_cerrado["revisiones"] if r["decision"] == "CERRAR"]
        self.assertEqual(len(revisiones), 1)
        revision = revisiones[0]
        self.assertEqual(revision["motivo"], cierre["motivo"])
        self.assertCountEqual(revision["evidenciaIds"], cierre["evidenciaIds"])
        self.assertEqual(revision["actorId"], "auditor-sim")
        self.assertEqual(datetime.fromisoformat(revision["instante"]).utcoffset(), UTC.utcoffset(None))
        recargada = self.consultar(f"/auditorias/{auditoria_id}")["evaluaciones"]
        misma = next(e for e in recargada if e["evaluacionId"] == evaluacion_b["evaluacionId"])
        self.assertEqual(misma["estado"], "POSIBLE_INCONSISTENCIA")
        self.assertEqual(evaluacion_b["riesgoPreliminar"], "MEDIO")
        self.assertEqual(misma["riesgoPreliminar"], evaluacion_b["riesgoPreliminar"])
        self.assertNotIn("riesgoFinal", revision)
        self.assertNotIn("accionPropuesta", revision)
        self.assertTrue(all(
            "riesgoPreliminar" not in e for e in recargada if e["evaluacionId"] != evaluacion_b["evaluacionId"]
        ))

    def test_cierres_concurrentes_guardan_una_decision_y_sus_campos_opcionales(self):
        auditoria_id, auditoria = self.ejecutar_auditoria()
        hallazgos = lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        hallazgo, = self.esperar(hallazgos, bool)
        b = next(e for e in auditoria["evaluaciones"] if e["evaluacionId"] == hallazgo["evaluacionId"])
        ruta = f"/hallazgos/{hallazgo['hallazgoId']}/revisiones"
        datos = {
            "versionEsperada": hallazgo["version"], "decision": "CERRAR",
            "motivo": "Contraste de la finalidad publicitaria con el registro de autorización.",
            "evidenciaIds": b["evidenciaIds"], "riesgoFinal": "ALTO",
            "accionPropuesta": "Revisar la lista sintética de envíos.",
        }
        invalida = self.cliente.post(
            ruta, json={**datos, "evidenciaIds": ["evidencia-ajena"]}, headers=self.auditor,
        )
        self.assertEqual(invalida.status_code, 422)
        self.assertEqual(invalida.json()["codigo"], "EVIDENCIA_INVALIDA")

        simultaneos = Barrier(2, timeout=5)

        def cerrar():
            simultaneos.wait()
            return self.cliente.post(ruta, json=datos, headers=self.auditor)

        with ThreadPoolExecutor(max_workers=2) as grupo:
            respuestas = [grupo.submit(cerrar) for _ in range(2)]
            self.assertCountEqual([r.result().status_code for r in respuestas], [201, 409])

        cerrado, = hallazgos()
        revision, = cerrado["revisiones"]
        self.assertEqual(cerrado["estado"], "CERRADO")
        for campo in ("decision", "motivo", "riesgoFinal", "accionPropuesta"):
            self.assertEqual(revision[campo], datos[campo])
        self.assertCountEqual(revision["evidenciaIds"], datos["evidenciaIds"])
        self.assertEqual(revision["actorId"], "auditor-sim")
        self.assertEqual(datetime.fromisoformat(revision["instante"]).utcoffset(), UTC.utcoffset(None))
        misma = next(e for e in self.consultar(f"/auditorias/{auditoria_id}")["evaluaciones"]
                     if e["evaluacionId"] == b["evaluacionId"])
        self.assertEqual(misma["riesgoPreliminar"], b["riesgoPreliminar"])
        with transaccion() as conexion:
            self.assertEqual(conexion.execute("SELECT count(*) FROM outbox_hallazgos").fetchone(), (1,))

    def test_consultas_y_revisiones_dan_el_mismo_404_para_ajeno_e_inexistente(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        hallazgo, = self.esperar(lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"], bool)
        ajeno = crear_sesion(Sesion("auditor-ajeno", "ORG-AJENA", "AUDITOR"), datetime(2100, 1, 1, tzinfo=UTC))
        headers = {"Authorization": f"Bearer {ajeno}"}
        inexistente = str(uuid4())
        pares = [
            (f"/auditorias/{auditoria_id}", f"/auditorias/{inexistente}"),
            (f"/auditorias/{auditoria_id}/trazas", f"/auditorias/{inexistente}/trazas"),
            (f"/hallazgos?auditoriaId={auditoria_id}", f"/hallazgos?auditoriaId={inexistente}"),
        ]
        for propio, ausente in pares:
            for ruta in (propio, ausente):
                respuesta = self.cliente.get(ruta, headers=headers)
                self.assertEqual((respuesta.status_code, respuesta.json()["codigo"]), (404, "RECURSO_NO_ENCONTRADO"))
        for id_hallazgo in (hallazgo["hallazgoId"], inexistente):
            respuesta = self.cliente.post(
                f"/hallazgos/{id_hallazgo}/revisiones", headers=headers, json={
                    "versionEsperada": 1, "decision": "CERRAR", "motivo": "Prueba sintética",
                    "evidenciaIds": ["referencia-sintetica"],
                },
            )
            self.assertEqual((respuesta.status_code, respuesta.json()["codigo"]), (404, "RECURSO_NO_ENCONTRADO"))
