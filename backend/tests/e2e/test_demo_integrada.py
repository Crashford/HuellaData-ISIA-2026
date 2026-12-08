"""Prueba E2E integrada: un solo ID recorriendo P1 (MCP), P2 (reproducción), P3 (RAG + Gemini reales) y cierre (T029)."""

from contextlib import ExitStack
import os
from unittest import skipUnless
from unittest.mock import patch

from apoyo_p1 import PruebaAuditoriaP1
from apoyo_p3 import ACCION, CORPUS, VERSION_GLOSARIO, VERSION_POLITICA


@skipUnless(
    os.environ.get("GEMINI_API_KEY", "").strip() and os.environ.get("GEMINI_MODEL", "").strip(),
    "Requiere GEMINI_API_KEY y GEMINI_MODEL en el servidor para ejecutar la demo integrada T029.",
)
class DemoIntegradaE2ETests(PruebaAuditoriaP1):
    def test_recorrido_completo_un_solo_id_p1_p2_p3_y_cierre(self):
        # 1. P1: Agente en servidor + MCP real por stdio sobre casos sintéticos A/B/C.
        auditoria_id, auditoria = self.ejecutar_auditoria()
        self.assertEqual(auditoria["estado"], "COMPLETADA_PARCIAL")
        evaluaciones = {(e["eventoId"], e["idRN"]): e for e in auditoria["evaluaciones"]}
        eval_a = evaluaciones["EV-SIM-001", "RN-02"]
        eval_b = evaluaciones["EV-SIM-002", "RN-02"]
        eval_c = evaluaciones["EV-SIM-003", "RN-02"]
        self.assertEqual(eval_a["estado"], "SIN_HALLAZGO")
        self.assertEqual(eval_b["estado"], "POSIBLE_INCONSISTENCIA")
        self.assertEqual(eval_b["riesgoPreliminar"], "MEDIO")
        self.assertEqual(eval_c["estado"], "INDETERMINADO")

        trazas_p1 = self.consultar(f"/auditorias/{auditoria_id}/trazas", etapa="P1")["eventos"]
        obs_c = [e for e in trazas_p1 if e["tipo_evento"] == "COBERTURA_PARCIAL" and e["origen"] == "AGENTE"]
        self.assertEqual(len(obs_c), 1)
        self.assertIn(obs_c[0]["referencia_interna"]["id"], eval_c["coberturaIds"])

        # Mantener B abierto (EN_REVISION) durante P2 y P3.
        hallazgo, = self.esperar(
            lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"],
            bool,
        )
        ruta_hallazgo = f"/hallazgos/{hallazgo['hallazgoId']}"
        ruta_rec = f"{ruta_hallazgo}/recomendaciones"
        apertura = self.cliente.post(
            f"{ruta_hallazgo}/revisiones",
            headers=self.auditor,
            json={
                "versionEsperada": hallazgo["version"],
                "decision": "REVISAR",
                "motivo": "Inicio de revisión integrada manteniendo B abierto durante P2 y P3.",
                "evidenciaIds": eval_b["evidenciaIds"],
            },
        )
        self.assertEqual(apertura.status_code, 201, apertura.text)
        version_b = apertura.json()["version"]

        # 2. P2: Exportar y reproducir el mismo ID con cero llamadas externas.
        with ExitStack() as bloqueos:
            puertos = {
                "fuentes": "src.integraciones.servidor_mcp.FuentesSinteticas.consultar",
                "MCP": "src.auditoria.agente.abrir_mcp",
                "subprocesos": "src.integraciones.cliente_mcp.subprocess.Popen",
                "RAG": "src.hallazgos.recomendaciones.recuperar_fragmentos",
                "Gemini": "src.hallazgos.recomendaciones.inferir_recomendacion",
                "red": "socket.create_connection",
            }
            guardas = {
                nombre: bloqueos.enter_context(patch(puerto, side_effect=AssertionError(nombre)))
                for nombre, puerto in puertos.items()
            }
            paquete = self.consultar(f"/auditorias/{auditoria_id}/paquete")
            reproduccion = self.cliente.post(
                f"/auditorias/{auditoria_id}/reproducciones",
                headers=self.auditor,
                json=paquete,
            )
            for guarda in guardas.values():
                guarda.assert_not_called()

        self.assertEqual(reproduccion.status_code, 200, reproduccion.text)
        salida_p2 = reproduccion.json()
        self.assertTrue(salida_p2["coincide"])
        self.assertEqual(
            {(c["eventoId"], c["idRN"]): c["reproducido"]["estado"] for c in salida_p2["comparaciones"]},
            {
                ("EV-SIM-001", "RN-02"): "SIN_HALLAZGO",
                ("EV-SIM-002", "RN-02"): "POSIBLE_INCONSISTENCIA",
                ("EV-SIM-003", "RN-02"): "INDETERMINADO",
            },
        )
        trazas_p2 = self.consultar(f"/auditorias/{auditoria_id}/trazas", etapa="P2")["eventos"]
        self.assertEqual([(e["tipo_evento"], e["estado"]) for e in trazas_p2], [("MOTOR_EJECUTADO", "OK")])

        # 3. P3: RAG real + dos inferencias reales con Gemini (política aplicable y glosario).
        resp_politica = self.cliente.post(
            ruta_rec, headers=self.auditor, json={"corpusVersion": VERSION_POLITICA},
        )
        self.assertEqual(resp_politica.status_code, 201, resp_politica.text)
        rec_politica = resp_politica.json()
        self.assertEqual(rec_politica["estado"], "RECOMENDADA")
        self.assertEqual(rec_politica["corpusVersion"], VERSION_POLITICA)
        afirmacion, = rec_politica["afirmaciones"]
        self.assertEqual(afirmacion["codigoAccion"], ACCION)
        self.assertEqual(afirmacion["texto"], CORPUS["catalogoAcciones"][0]["texto"])
        cita, = afirmacion["citas"]
        self.assertEqual(cita["fragmentoId"], "POL-SIM-01@1#publicidad")
        self.assertIn(cita["extracto"], rec_politica["fragmentosRecuperados"][0]["textoMinimizado"])

        resp_glosario = self.cliente.post(
            ruta_rec, headers=self.auditor, json={"corpusVersion": VERSION_GLOSARIO},
        )
        self.assertEqual(resp_glosario.status_code, 201, resp_glosario.text)
        rec_glosario = resp_glosario.json()
        self.assertEqual(rec_glosario["estado"], "ABSTENCION")
        self.assertEqual(rec_glosario["motivoCodigo"], "SOPORTE_INSUFICIENTE")
        self.assertEqual(rec_glosario["afirmaciones"], [])

        trazas_p3 = self.consultar(f"/auditorias/{auditoria_id}/trazas", etapa="P3")["eventos"]
        self.assertEqual(
            [(e["tipo_evento"], e["origen"], e["estado"]) for e in trazas_p3],
            [
                ("RAG_RESULTADO", "BACKEND", "OK"),
                ("GENAI_RESULTADO", "BACKEND", "RECOMENDADA"),
                ("RAG_RESULTADO", "BACKEND", "OK"),
                ("GENAI_RESULTADO", "BACKEND", "ABSTENCION"),
                ("ABSTENCION_EVIDENCIA_INSUFICIENTE", "AGENTE", "ABSTENCION"),
            ],
        )

        # B sigue abierto (EN_REVISION) antes del cierre final.
        b_antes_cierre, = self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        self.assertEqual(b_antes_cierre["estado"], "EN_REVISION")

        # 4. Cierre humano final y bloqueo 409 posterior conservando salidas previas.
        cierre = self.cliente.post(
            f"{ruta_hallazgo}/revisiones",
            headers=self.auditor,
            json={
                "versionEsperada": version_b,
                "decision": "CERRAR",
                "motivo": "Cotejada la reproducción P2, la pauta de POL-SIM-01 y la abstención del glosario.",
                "evidenciaIds": eval_b["evidenciaIds"],
                "riesgoFinal": "ALTO",
                "accionPropuesta": "Verificar autorización de publicidad antes de nuevos envíos.",
            },
        )
        self.assertEqual(cierre.status_code, 201, cierre.text)
        self.assertEqual(cierre.json()["estado"], "CERRADO")

        with (
            patch("src.hallazgos.recomendaciones.recuperar_fragmentos", side_effect=AssertionError("RAG")) as rag_guard,
            patch("src.hallazgos.recomendaciones.inferir_recomendacion", side_effect=AssertionError("Gemini")) as gen_guard,
        ):
            tras_cierre = self.cliente.post(
                ruta_rec, headers=self.auditor, json={"corpusVersion": VERSION_POLITICA},
            )
            rag_guard.assert_not_called()
            gen_guard.assert_not_called()
        self.assertEqual(tras_cierre.status_code, 409, tras_cierre.text)
        self.assertEqual(tras_cierre.json()["codigo"], "HALLAZGO_CERRADO")

        conservadas = self.consultar(ruta_rec)["recomendaciones"]
        self.assertEqual(
            [(r["ejecucionP3Id"], r["estado"]) for r in conservadas],
            [(rec_politica["ejecucionP3Id"], "RECOMENDADA"), (rec_glosario["ejecucionP3Id"], "ABSTENCION")],
        )
        auditoria_final = self.consultar(f"/auditorias/{auditoria_id}")
        eval_b_final = next(
            e for e in auditoria_final["evaluaciones"]
            if e["eventoId"] == "EV-SIM-002" and e["idRN"] == "RN-02"
        )
        self.assertEqual(eval_b_final["estado"], "POSIBLE_INCONSISTENCIA")
        self.assertEqual(eval_b_final["riesgoPreliminar"], "MEDIO")
