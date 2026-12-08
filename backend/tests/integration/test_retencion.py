"""Pruebas de limpieza física por categoría de retención con reloj controlado (T027)."""

from datetime import UTC, datetime, timedelta

from apoyo_p1 import ORGANIZACION, PruebaAuditoriaP1
from src.configuracion import Categoria, Retencion
from src.persistencia import transaccion
from src.retencion import PLAZOS_APROBADOS, ejecutar_limpieza


class RetencionFisicaTests(PruebaAuditoriaP1):
    def test_limpieza_fisica_respeta_plazos_y_conserva_historial_con_referencias_expiradas(self):
        auditoria_id, auditoria = self.ejecutar_auditoria()
        evaluacion_b = next(
            e for e in auditoria["evaluaciones"]
            if e["eventoId"] == "EV-SIM-002" and e["idRN"] == "RN-02"
        )
        hallazgo, = self.esperar(
            lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"],
            bool,
        )
        cierre = self.cliente.post(
            f"/hallazgos/{hallazgo['hallazgoId']}/revisiones",
            headers=self.auditor,
            json={
                "versionEsperada": hallazgo["version"],
                "decision": "CERRAR",
                "motivo": "Cierre de prueba para verificar conservación del historial tras expirar evidencias.",
                "evidenciaIds": evaluacion_b["evidenciaIds"],
            },
        )
        self.assertEqual(cierre.status_code, 201, cierre.text)

        base = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
        with transaccion() as conexion:
            conexion.execute(
                "UPDATE auditorias SET terminada_en = %s WHERE org_id = %s AND auditoria_id = %s",
                (base, ORGANIZACION, auditoria_id),
            )
            conexion.execute(
                "UPDATE eventos_ejecucion SET fecha_hora = %s WHERE org_id = %s AND auditoria_id = %s",
                (base, ORGANIZACION, auditoria_id),
            )
            conexion.execute(
                "UPDATE snapshots_auditoria SET sellado_en = %s, expira_en = NULL WHERE org_id = %s AND auditoria_id = %s",
                (base, ORGANIZACION, auditoria_id),
            )
            conexion.execute(
                "UPDATE coberturas SET evidencia_expira_en = NULL WHERE org_id = %s AND auditoria_id = %s",
                (ORGANIZACION, auditoria_id),
            )
            conexion.execute(
                "UPDATE revisiones_hallazgo SET instante = %s WHERE org_id = %s AND hallazgo_id = %s",
                (base, ORGANIZACION, hallazgo["hallazgoId"]),
            )

        reloj = [base]
        retencion = Retencion(PLAZOS_APROBADOS, reloj=lambda: reloj[0])

        # 1. Día 29: nada ha vencido.
        reloj[0] = base + timedelta(days=29)
        r29 = ejecutar_limpieza(retencion, ahora=reloj[0])
        self.assertEqual((r29.logs_eliminados, r29.evidencias_eliminadas, r29.snapshots_eliminados, r29.historial_eliminado), (0, 0, 0, 0))

        # 2. Día 30: vencen solo los logs operativos (30 días).
        reloj[0] = base + timedelta(days=30)
        r30 = ejecutar_limpieza(retencion, ahora=reloj[0])
        self.assertGreater(r30.logs_eliminados, 0)
        self.assertEqual((r30.evidencias_eliminadas, r30.snapshots_eliminados, r30.historial_eliminado), (0, 0, 0))
        with transaccion() as conexion:
            self.assertEqual(
                conexion.execute(
                    "SELECT count(*) FROM eventos_ejecucion WHERE org_id = %s AND auditoria_id = %s",
                    (ORGANIZACION, auditoria_id),
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                conexion.execute(
                    "SELECT count(*) FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s",
                    (ORGANIZACION, auditoria_id),
                ).fetchone()[0],
                1,
            )

        # 3. Día 90: vencen evidencias (90 días) y snapshots (90 días), pero el historial sigue vigente (365 días).
        reloj[0] = base + timedelta(days=90)
        r90 = ejecutar_limpieza(retencion, ahora=reloj[0])
        self.assertGreater(r90.evidencias_eliminadas, 0)
        self.assertEqual(r90.snapshots_eliminados, 1)
        self.assertEqual(r90.revisiones_marcadas_expiradas, 1)
        self.assertEqual(r90.historial_eliminado, 0)

        with transaccion() as conexion:
            self.assertEqual(
                conexion.execute(
                    "SELECT count(*) FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s",
                    (ORGANIZACION, auditoria_id),
                ).fetchone()[0],
                0,
            )
            items_restantes = conexion.execute(
                "SELECT count(*) FROM coberturas WHERE org_id = %s AND auditoria_id = %s AND items <> '[]'::jsonb",
                (ORGANIZACION, auditoria_id),
            ).fetchone()[0]
            self.assertEqual(items_restantes, 0)

        # El historial conserva la decisión y marca sus referencias de evidencia como expiradas.
        hallazgo_conservado, = self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        self.assertEqual(hallazgo_conservado["estado"], "CERRADO")
        revision, = hallazgo_conservado["revisiones"]
        self.assertEqual(revision["decision"], "CERRAR")
        self.assertCountEqual(revision["evidenciaIds"], evaluacion_b["evidenciaIds"])
        self.assertTrue(revision["evidenciasExpiradas"])

        # 4. Día 364: el historial aún se conserva.
        reloj[0] = base + timedelta(days=364)
        r364 = ejecutar_limpieza(retencion, ahora=reloj[0])
        self.assertEqual(r364.historial_eliminado, 0)

        # 5. Día 365: vence el historial y se elimina físicamente.
        reloj[0] = base + timedelta(days=365)
        r365 = ejecutar_limpieza(retencion, ahora=reloj[0])
        self.assertEqual(r365.historial_eliminado, 1)
        self.assertEqual(self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"], [])
