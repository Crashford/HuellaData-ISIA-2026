from datetime import UTC, datetime

from apoyo_p1 import PruebaAuditoriaP1, SOLICITUD


class ContratoAuditoriaP1Tests(PruebaAuditoriaP1):
    def test_misma_clave_y_solicitud_canonica_conservan_la_referencia(self):
        auditoria_id = self.aceptar()
        equivalente = {
            **SOLICITUD,
            "desde": "2026-10-31T19:00:00-05:00",
            "fuentes": list(reversed(SOLICITUD["fuentes"])),
        }
        self.assertEqual(self.aceptar(solicitud=equivalente), auditoria_id)
        pendiente = self.consultar(f"/auditorias/{auditoria_id}")
        self.assertEqual(pendiente["auditoriaId"], auditoria_id)
        self.assertEqual(pendiente["estado"], "PENDIENTE")
        self.assertEqual(pendiente["evaluaciones"], [])

    def test_clave_reutilizada_con_otro_intervalo_devuelve_409(self):
        self.aceptar()
        respuesta = self.solicitar(solicitud={**SOLICITUD, "hasta": "2026-11-03T00:00:00Z"})
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()["codigo"], "CLAVE_REUTILIZADA")

    def test_aceptacion_exige_sesion_y_rol_de_auditor(self):
        respuestas = [
            self.cliente.post(
                "/auditorias", json=SOLICITUD,
                headers={**credencial, "Idempotency-Key": "acceso-p1"},
            ).status_code
            for credencial in ({}, self.lector)
        ]
        self.assertEqual(respuestas, [401, 403], "Falta el contrato de acceso de POST /auditorias.")


    def test_trazas_ordenadas_de_la_misma_auditoria_con_resultados_mcp(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        ruta = f"/auditorias/{auditoria_id}/trazas"
        eventos = self.consultar(ruta, etapa="P1")["eventos"]
        secuencias = [evento["secuencia"] for evento in eventos]
        self.assertEqual(secuencias, sorted(set(secuencias)))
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
        auditoria_id, auditoria = self.ejecutar_auditoria()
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
        self.assertEqual(self.cliente.post(ruta, json=cierre, headers=self.auditor).status_code, 201)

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
