from datetime import datetime
from hashlib import sha256
from unittest import TestCase

from apoyo_p1 import DATOS, PruebaAuditoriaP1


class DatosAuditoriaAbcTests(TestCase):
    def test_las_fuentes_sinteticas_aislan_el_fallo_de_c(self):
        self.assertEqual(DATOS["organizacionId"], "ORG-SIM")
        self.assertEqual(set(DATOS["solicitud"]["fuentes"]), {"crm", "documental"})
        desde = datetime.fromisoformat(DATOS["solicitud"]["desde"])
        hasta = datetime.fromisoformat(DATOS["solicitud"]["hasta"])
        eventos = {evento["identificadorFicticio"]: evento for evento in DATOS["eventos"]}
        self.assertEqual(set(eventos), {"T-SIM-001", "T-SIM-002", "T-SIM-003"})
        self.assertTrue(all(desde <= datetime.fromisoformat(e["instante"]) < hasta for e in eventos.values()))
        self.assertEqual([eventos[id]["finalidad"] for id in sorted(eventos)], ["FACTURACION", "PUBLICIDAD", "PUBLICIDAD"])
        self.assertEqual(DATOS["fallosDocumentales"], {"T-SIM-003": "FUENTE_NO_DISPONIBLE"})
        self.assertEqual(set(DATOS["historial"]), {"T-SIM-001", "T-SIM-002"})
        registros = DATOS["eventos"] + [a for h in DATOS["historial"].values() for a in h]
        for registro in registros:
            evidencia = registro["evidencia"]
            self.assertEqual(
                evidencia["hash"], sha256(evidencia["contenidoSintetico"].encode()).hexdigest()
            )
        for titular, historial in DATOS["historial"].items():
            self.assertEqual(len(historial), 1)
            autorizacion = historial[0]
            self.assertEqual(autorizacion["finalidades"], ["FACTURACION"])
            instante = datetime.fromisoformat(eventos[titular]["instante"])
            self.assertLessEqual(datetime.fromisoformat(autorizacion["desde"]), instante)
            self.assertLess(instante, datetime.fromisoformat(autorizacion["hasta"]))


class RecorridoP1Tests(PruebaAuditoriaP1):
    def test_a_b_c_y_referencia_de_cobertura_compartida_por_agente_y_motor(self):
        auditoria_id, auditoria = self.ejecutar_auditoria()
        esperados = {
            "EV-SIM-001": "SIN_HALLAZGO",
            "EV-SIM-002": "POSIBLE_INCONSISTENCIA",
            "EV-SIM-003": "INDETERMINADO",
        }
        por_evento = {
            e["eventoId"]: e for e in auditoria["evaluaciones"] if e["idRN"] == "RN-02"
        }
        self.assertEqual({id: e["estado"] for id, e in por_evento.items()}, esperados)
        envio_b = next(e for e in DATOS["eventos"] if e["eventoId"] == "EV-SIM-002")
        autorizacion_b, = DATOS["historial"][envio_b["identificadorFicticio"]]
        self.assertCountEqual(por_evento[envio_b["eventoId"]]["evidenciaIds"], [
            envio_b["evidencia"]["idOrigenFicticio"],
            autorizacion_b["evidencia"]["idOrigenFicticio"],
        ])
        ruta = f"/auditorias/{auditoria_id}"
        primera = self.consultar(ruta, limite=1)
        siguiente = self.consultar(ruta, limite=2, cursor=primera["siguienteCursor"])
        self.assertEqual(primera["evaluaciones"] + siguiente["evaluaciones"], auditoria["evaluaciones"])
        self.assertIsNone(siguiente["siguienteCursor"])
        cobertura = {fila["coberturaId"]: fila for fila in auditoria["cobertura"]}
        eventos = self.consultar(f"/auditorias/{auditoria_id}/trazas", etapa="P1")["eventos"]
        for evento_id, evaluacion in por_evento.items():
            self.assertTrue(evaluacion["versionRN"])
            self.assertTrue(evaluacion["evidenciaIds"])
            usada = [cobertura[id] for id in evaluacion["coberturaIds"]]
            self.assertTrue(any(c["fuenteId"] == "crm" and c["estado"] == "COMPLETA" for c in usada))
            documental = [c for c in usada if c["fuenteId"] == "documental"]
            self.assertTrue(documental)
            if evento_id != "EV-SIM-003":
                self.assertTrue(all(c["estado"] == "COMPLETA" for c in documental))
                continue
            incompleta = [c for c in documental if c["estado"] in {"PARCIAL", "NO_DISPONIBLE"}]
            self.assertEqual(len(incompleta), 1)
            c = incompleta[0]
            self.assertEqual(c["ambito"], "T-SIM-003")
            self.assertEqual(c["errorCodigo"], "FUENTE_NO_DISPONIBLE")
            observaciones = [
                e for e in eventos
                if e["tipo_evento"] == "COBERTURA_PARCIAL" and e["origen"] == "AGENTE"
            ]
            self.assertEqual(len(observaciones), 1)
            observacion = observaciones[0]
            self.assertEqual(observacion["auditoria_id"], auditoria_id)
            self.assertEqual(observacion["codigo_motivo"], c["errorCodigo"])
            self.assertEqual(observacion["referencia_interna"]["id"], c["coberturaId"])
