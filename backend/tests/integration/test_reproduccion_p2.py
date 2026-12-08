from contextlib import ExitStack
import sys
from unittest.mock import patch

from apoyo_p1 import PruebaAuditoriaP1
from src.persistencia import transaccion


class ReproduccionP2Tests(PruebaAuditoriaP1):
    def test_reproduce_a_b_c_sin_puertos_externos_y_conserva_el_historial(self):
        auditoria_id, auditoria = self.ejecutar_auditoria()
        ruta = f"/auditorias/{auditoria_id}"
        resultados = {(e["eventoId"], e["idRN"]): e for e in auditoria["evaluaciones"]}
        b = resultados["EV-SIM-002", "RN-02"]
        consultar_hallazgos = lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        hallazgo, = self.esperar(consultar_hallazgos, bool)
        revision = self.cliente.post(
            f"/hallazgos/{hallazgo['hallazgoId']}/revisiones", headers=self.auditor,
            json={
                "versionEsperada": hallazgo["version"], "decision": "REVISAR",
                "motivo": "Evidencias sintéticas cotejadas para la auditoría.",
                "evidenciaIds": b["evidenciaIds"], "riesgoFinal": "ALTO",
            },
        )
        self.assertEqual(revision.status_code, 201)
        antes = consultar_hallazgos()
        self.assertEqual(antes[0]["estado"], "EN_REVISION")
        self.assertEqual(len(antes[0]["revisiones"]), 1)
        p1 = self.consultar(f"{ruta}/trazas", etapa="P1")
        with ExitStack() as bloqueos:
            # P2 también corre con los módulos de P3 indisponibles.
            bloqueos.enter_context(patch.dict(sys.modules, {
                "src.cumplimiento.recuperacion": None,
                "src.hallazgos.gemini": None,
            }))
            puertos = {
                "fuentes": "src.integraciones.servidor_mcp.FuentesSinteticas.consultar",
                "MCP": "src.auditoria.agente.abrir_mcp",
                "procesos externos": "src.integraciones.cliente_mcp.subprocess.Popen",
                "Gemini": "scripts.verificar_gemini.infer",
                "transporte de red": "socket.create_connection",
            }
            prohibidos = {
                nombre: bloqueos.enter_context(patch(puerto, side_effect=AssertionError(nombre)))
                for nombre, puerto in puertos.items()
            }
            paquete = self.consultar(f"{ruta}/paquete")
            repeticion = self.cliente.post(f"{ruta}/reproducciones", json=paquete, headers=self.auditor)
            for doble in prohibidos.values():
                doble.assert_not_called()
        self.assertEqual(repeticion.status_code, 200)
        salida = repeticion.json()
        self.assertTrue(salida["coincide"])
        self.assertEqual(
            {(r["eventoId"], r["idRN"]): r["reproducido"]["estado"] for r in salida["comparaciones"]},
            {("EV-SIM-001", "RN-02"): "SIN_HALLAZGO", ("EV-SIM-002", "RN-02"): "POSIBLE_INCONSISTENCIA",
             ("EV-SIM-003", "RN-02"): "INDETERMINADO"},
        )
        for comparacion in salida["comparaciones"]:
            original = resultados[comparacion["eventoId"], comparacion["idRN"]]
            for campo in ("estado", "evidenciaIds", "coberturaIds"):
                self.assertEqual(comparacion["original"][campo], original[campo])
                self.assertEqual(comparacion["reproducido"][campo], original[campo])
        self.assertEqual(consultar_hallazgos(), antes)
        self.assertEqual(self.consultar(ruta), auditoria)
        self.assertEqual(self.consultar(f"{ruta}/trazas", etapa="P1"), p1)
        evento, = self.consultar(f"{ruta}/trazas", etapa="P2")["eventos"]
        self.assertEqual((evento["origen"], evento["tipo_evento"], evento["estado"]), ("BACKEND", "MOTOR_EJECUTADO", "OK"))
        self.assertEqual(evento["detalles"]["versionMotor"], auditoria["motorVersion"])
        self.assertEqual(evento["referencia_interna"], {"tipo": "REPRODUCCION", "id": evento["ejecucion_id"]})

    def test_resultado_distinto_se_informa_y_no_se_corrige_el_original(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        ruta = f"/auditorias/{auditoria_id}"
        paquete = self.consultar(f"{ruta}/paquete")
        with transaccion() as conexion:
            conexion.execute(
                "UPDATE evaluaciones_auditoria SET evidencia_ids = ARRAY['EVIDENCIA-SIM-DISTINTA']"
                " WHERE auditoria_id = %s AND evento_id = 'EV-SIM-002'",
                (auditoria_id,),
            )
        alterada = self.consultar(ruta)
        respuesta = self.cliente.post(f"{ruta}/reproducciones", json=paquete, headers=self.auditor)
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.json()["coincide"])
        self.assertEqual(self.consultar(ruta), alterada)
