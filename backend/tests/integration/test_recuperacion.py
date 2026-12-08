"""Reinicio del proceso real en límites de confirmación de P1."""

import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from apoyo_p1 import ORGANIZACION, PruebaAuditoriaP1, proceso
from src import worker
from src.auditoria import agente
from src.auditoria.registro import listar_eventos
from src.auditoria.snapshot import cargar_snapshot, listar_evaluaciones
from src.integraciones import cobertura
from src.persistencia import transaccion

SALIDA_CORTE = 73
PAUSAS = {"HUELLADATA_REINTENTOS_SEGUNDOS": "0,0"}


def _worker_de_prueba(etapa):
    def terminar(*args, **kwargs):
        os._exit(SALIDA_CORTE)

    if etapa == "solicitud":
        with patch.object(worker, "reclamar_trabajo", terminar):
            worker.main()
    elif etapa == "pagina":
        capturar = cobertura.capturar_cobertura
        guardar = cobertura.guardar_avance

        def pagina_pequena(cliente, lectura, **opciones):
            return capturar(cliente, lectura, limite=1, **opciones)

        def cortar_despues_de_pagina(*args, **opciones):
            avance = guardar(*args, **opciones)
            if avance.lectura.fuente_id == "crm" and avance.cursor_confirmado is not None:
                terminar()
            return avance

        with patch.object(agente, "capturar_cobertura", pagina_pequena), patch.object(
            cobertura, "guardar_avance", cortar_despues_de_pagina,
        ):
            worker.main()
    elif etapa == "snapshot":
        original = agente.sellar_snapshot

        def cortar_despues_del_sello(*args, **opciones):
            original(*args, **opciones)
            terminar()

        with patch.object(agente, "sellar_snapshot", cortar_despues_del_sello):
            worker.main()
    elif etapa == "acuse":
        original = worker.proyectar_finalizacion

        def cortar_despues_de_proyectar(*args):
            original(*args)
            terminar()

        with patch.object(worker, "proyectar_finalizacion", cortar_despues_de_proyectar):
            worker.main()


class RecuperacionP1Tests(PruebaAuditoriaP1):
    def _interrumpir(self, etapa):
        entorno = {**PAUSAS, "PYTHONPATH": os.pathsep.join([
            str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", ""),
        ])}
        with proceso(
            "integration.test_recuperacion", argumentos=(etapa,), entorno=entorno, stdout=subprocess.DEVNULL,
        ) as hijo:
            self.assertEqual(hijo.wait(timeout=25), SALIDA_CORTE)

    def _avance(self, auditoria_id):
        with transaccion() as conexion:
            crm = conexion.execute(
                """
                SELECT cobertura_id, cursor_confirmado, intentos, items, estado FROM coberturas
                WHERE org_id = %s AND auditoria_id = %s AND fuente_id = 'crm'
                """,
                (ORGANIZACION, auditoria_id),
            ).fetchone()
            trabajo = conexion.execute(
                """
                SELECT auditoria_id, intento, generacion FROM trabajos_auditoria
                WHERE org_id = %s AND auditoria_id = %s
                """,
                (ORGANIZACION, auditoria_id),
            ).fetchone()
            acuse = conexion.execute(
                """
                SELECT entregado_en IS NOT NULL FROM outbox_auditoria
                WHERE org_id = %s AND agregado_id = %s AND tipo = 'AuditoriaFinalizada'
                """,
                (ORGANIZACION, auditoria_id),
            ).fetchone()
        return crm, trabajo, acuse

    def _reiniciar(self, etapa):
        auditoria_id = self.aceptar(clave=f"reinicio-{etapa}")
        self._interrumpir(etapa)
        crm, trabajo, acuse = self._avance(auditoria_id)
        snapshot = cargar_snapshot(ORGANIZACION, auditoria_id)
        previas = listar_evaluaciones(ORGANIZACION, auditoria_id)
        hallazgos = lambda: self.consultar("/hallazgos", auditoriaId=auditoria_id)["hallazgos"]
        proyectados = hallazgos()
        self.assertEqual(trabajo[0], auditoria_id)
        if etapa in {"solicitud", "pagina"}:
            self.assertIsNone(snapshot)
        if etapa == "solicitud":
            self.assertEqual(trabajo[1:], (0, 0))
            self.assertIsNone(crm)
        elif etapa == "pagina":
            self.assertIsNotNone(crm[1])
            self.assertEqual((crm[2], len(crm[3]), crm[4]), (1, 1, "PARCIAL"))
        else:
            self.assertIsNotNone(snapshot)
        if etapa == "acuse":
            self.assertEqual(acuse, (False,))
            self.assertEqual(len(previas), 3)
            self.assertEqual(len(proyectados), 1)
        else:
            self.assertEqual(previas, [])
            self.assertEqual(proyectados, [])

        # Simulamos el vencimiento del arrendamiento interrumpido sin esperar
        # sus 180 segundos. El reclamo siguiente usa la comprobación de producción.
        with transaccion() as conexion:
            conexion.execute(
                """
                UPDATE trabajos_auditoria SET lease_hasta = clock_timestamp() - interval '1 second'
                WHERE org_id = %s AND auditoria_id = %s AND lease_hasta IS NOT NULL
                """,
                (ORGANIZACION, auditoria_id),
            )
        with proceso("src.worker", entorno=PAUSAS, stdout=subprocess.DEVNULL):
            self.esperar(lambda: self._avance(auditoria_id)[2], lambda valor: valor == (True,))

        nuevo_crm, nuevo_trabajo, _ = self._avance(auditoria_id)
        self.assertEqual(self.aceptar(clave=f"reinicio-{etapa}"), auditoria_id)
        self.assertEqual(nuevo_trabajo[0], trabajo[0])
        self.assertEqual(nuevo_trabajo[1], nuevo_trabajo[2])
        if etapa == "acuse":
            self.assertEqual(nuevo_trabajo, trabajo)
        else:
            self.assertGreater(nuevo_trabajo[1], trabajo[1])
        if crm:
            self.assertEqual(nuevo_crm[0], crm[0])
            self.assertEqual(nuevo_crm[3][:len(crm[3])], crm[3])
        if etapa == "pagina":
            self.assertEqual(nuevo_crm[2], 2, "La página confirmada no debe volver a consultarse.")
        if snapshot:
            self.assertEqual(cargar_snapshot(ORGANIZACION, auditoria_id), snapshot)
            self.assertEqual(nuevo_crm[2], crm[2])

        resultados = listar_evaluaciones(ORGANIZACION, auditoria_id)
        self.assertEqual(
            [(e["evento_id"], e["id_rn"], e["estado"]) for e in resultados],
            [("EV-SIM-001", "RN-02", "SIN_HALLAZGO"),
             ("EV-SIM-002", "RN-02", "POSIBLE_INCONSISTENCIA"),
             ("EV-SIM-003", "RN-02", "INDETERMINADO")],
        )
        despues = hallazgos()
        self.assertEqual(len(despues), 1)
        self.assertEqual(despues[0]["evaluacionId"], str(resultados[1]["evaluacion_id"]))
        if previas:
            self.assertEqual(resultados, previas)
            self.assertEqual(despues, proyectados)
        traza = listar_eventos(ORGANIZACION, auditoria_id)
        self.assertEqual(sum(e["tipo_evento"] == "SNAPSHOT_SELLADO" for e in traza), 1)
        if etapa in {"pagina", "snapshot"}:
            self.assertTrue(any(e["estado"] == "INTERRUMPIDO" for e in traza))
        if etapa in {"snapshot", "acuse"}:
            sello = next(e["secuencia"] for e in traza if e["tipo_evento"] == "SNAPSHOT_SELLADO")
            self.assertFalse(any(e["tipo_evento"] == "MCP_RESULTADO" and e["secuencia"] > sello for e in traza))

    def test_reinicio_despues_de_aceptar(self):
        self._reiniciar("solicitud")

    def test_reinicio_despues_de_confirmar_una_pagina(self):
        self._reiniciar("pagina")

    def test_reinicio_despues_de_sellado(self):
        self._reiniciar("snapshot")

    def test_reinicio_despues_de_proyeccion_antes_del_acuse(self):
        self._reiniciar("acuse")


if __name__ == "__main__":
    _worker_de_prueba(sys.argv[1])
