from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from psycopg.types.json import Jsonb

from apoyo_p1 import ORGANIZACION, PruebaAuditoriaP1
from src.auditoria.canonico import huella
from src.persistencia import transaccion
from src.seguridad import Sesion, crear_sesion


class ContratoReproduccionTests(PruebaAuditoriaP1):
    def rutas(self, auditoria_id):
        base = f"/auditorias/{auditoria_id}"
        return f"{base}/paquete", f"{base}/reproducciones"

    def reproducir(self, ruta, paquete):
        return self.cliente.post(ruta, json=paquete, headers=self.auditor)

    def test_200_valido_y_422_con_paquete_modificado_y_hash_recalculado(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        exportar, reproducir = self.rutas(auditoria_id)
        paquete = self.consultar(exportar)
        self.assertEqual(paquete["digest"], huella(paquete["snapshot"]))
        cambiado = deepcopy(paquete)
        cambiado["snapshot"]["eventos"][0]["finalidad"] = "PUBLICIDAD"
        cambiado["digest"] = huella(cambiado["snapshot"])
        for alterado in (
            cambiado,
            {**paquete, "esquemaVersion": paquete["esquemaVersion"] + 1},
            {**paquete, "snapshotId": str(uuid4())},
            {**paquete, "auditoriaId": uuid4().hex},
        ):
            resultado = self.reproducir(reproducir, alterado)
            self.assertEqual((resultado.status_code, resultado.json()["codigo"]), (422, "PAQUETE_ALTERADO"))
        # Una reordenación de claves conserva la huella canónica.
        valido = {**paquete, "snapshot": dict(reversed(list(paquete["snapshot"].items())))}
        resultado = self.reproducir(reproducir, valido)
        self.assertEqual(resultado.status_code, 200)
        self.assertTrue(resultado.json()["coincide"])

    def test_409_si_falta_una_version_original(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        exportar, reproducir = self.rutas(auditoria_id)
        original = self.consultar(exportar)["snapshot"]
        for dependencia in ("motor", "regla", "politica", "precedencia"):
            with self.subTest(dependencia=dependencia):
                retenido = deepcopy(original)
                if dependencia == "motor":
                    retenido["motorVersion"] = "999"
                elif dependencia == "regla":
                    retenido["politicas"][0]["reglas"][0]["version"] = "999"
                elif dependencia == "politica":
                    del retenido["politicas"][0]["version"]
                else:
                    retenido["politicas"][0]["precedencia_version"] = "999"
                # Simula un registro histórico íntegro con una versión fuera de servicio.
                with transaccion() as conexion:
                    conexion.execute(
                        "UPDATE auditorias SET motor_version = %s, politicas = %s WHERE auditoria_id = %s",
                        (retenido["motorVersion"], Jsonb(retenido["politicas"]), auditoria_id),
                    )
                    conexion.execute(
                        "UPDATE snapshots_auditoria SET contenido = %s, digest = %s WHERE auditoria_id = %s",
                        (Jsonb(retenido), huella(retenido), auditoria_id),
                    )
                resultado = self.reproducir(reproducir, self.consultar(exportar))
                self.assertEqual((resultado.status_code, resultado.json()["codigo"]), (409, "VERSION_NO_DISPONIBLE"))

    def test_410_en_exportacion_y_reproduccion_con_snapshot_o_evidencia_vencida(self):
        auditoria_id, _ = self.ejecutar_auditoria()
        exportar, reproducir = self.rutas(auditoria_id)
        ahora = datetime(2030, 1, 1, tzinfo=UTC)
        vencimiento = ahora + timedelta(hours=1)
        for categoria in ("snapshot", "evidencia", "configurada"):
            with self.subTest(categoria=categoria), patch.dict("os.environ", {
                "HUELLADATA_RETENCION_SNAPSHOTS_DIAS": "",
                "HUELLADATA_RETENCION_EVIDENCIAS_DIAS": "1" if categoria == "configurada" else "",
            }):
                with transaccion() as conexion:
                    conexion.execute("UPDATE auditorias SET terminada_en = %s", (vencimiento - timedelta(days=1),))
                    conexion.execute(
                        "UPDATE snapshots_auditoria SET expira_en = %s",
                        (vencimiento if categoria == "snapshot" else vencimiento + timedelta(days=1),),
                    )
                    conexion.execute(
                        "UPDATE coberturas SET evidencia_expira_en = %s WHERE items <> '[]'::jsonb",
                        (vencimiento if categoria == "evidencia" else None,),
                    )
                with patch("src.auditoria.paquete.ahora_utc", return_value=ahora):
                    paquete = self.consultar(exportar)
                    self.assertEqual(datetime.fromisoformat(paquete["expiraEn"]), vencimiento)
                    self.assertEqual(self.reproducir(reproducir, paquete).status_code, 200)
                with patch("src.auditoria.paquete.ahora_utc", return_value=vencimiento):
                    for respuesta in (
                        self.cliente.get(exportar, headers=self.auditor),
                        self.reproducir(reproducir, {**paquete, "expiraEn": "2099-01-01T00:00:00Z"}),
                    ):
                        self.assertEqual((respuesta.status_code, respuesta.json()["codigo"]), (410, "PAQUETE_EXPIRADO"))
                with transaccion() as conexion:
                    self.assertEqual(conexion.execute("SELECT count(*) FROM snapshots_auditoria").fetchone(), (1,))
                    self.assertGreater(conexion.execute(
                        "SELECT count(*) FROM coberturas WHERE items <> '[]'::jsonb",
                    ).fetchone()[0], 0)

    def test_solicitud_pendiente_y_acceso_fuera_de_la_organizacion(self):
        auditoria_id = self.aceptar()
        exportar, reproducir = self.rutas(auditoria_id)
        respuesta = self.cliente.get(exportar, headers=self.auditor)
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()["codigo"], "PAQUETE_NO_DISPONIBLE")
        ajeno = crear_sesion(
            Sesion("auditor-ajeno", "ORG-AJENA", "AUDITOR"), datetime.now(UTC) + timedelta(hours=1),
        )
        paquete = {
            "esquemaVersion": 1, "auditoriaId": auditoria_id, "snapshotId": str(uuid4()),
            "expiraEn": None, "digest": "0" * 64, "snapshot": {},
        }
        for headers, esperado in (({}, 401), (self.lector, 403), ({"Authorization": f"Bearer {ajeno}"}, 404)):
            self.assertEqual(self.cliente.get(exportar, headers=headers).status_code, esperado)
            self.assertEqual(self.cliente.post(reproducir, json=paquete, headers=headers).status_code, esperado)
