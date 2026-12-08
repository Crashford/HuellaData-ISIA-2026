"""Orquesta P1 en el servidor desde un trabajo y unas versiones persistidas."""

from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

from ..identidad.modelo import VinculoOrigen
from ..integraciones.cliente_mcp import ErrorMcp, abrir_mcp
from ..integraciones.cobertura import AmbitoLectura, Cobertura, capturar_cobertura, cargar_cobertura
from ..integraciones.modelo import EventoFuente
from ..persistencia import transaccion
from .evaluacion_snapshot import VersionNoDisponible, evaluar_snapshot
from .motor import VERSION_MOTOR
from .outbox import guardar_evento_dominio
from .registro import DetallesMcp, Referencia, guardar_automatico, registrar_evento, registrar_resultado_mcp
from .snapshot import IntegridadSnapshot, cargar_snapshot, guardar_evaluacion, sellar_snapshot
from .trabajos import (
    Trabajo, TrabajoPerdido, aplazar_trabajo, bloquear_trabajo, cargar_auditoria, renovar_trabajo,
)


class LecturaAplazada(Exception):
    pass


def _leer(trabajo: Trabajo, cliente, ambito: AmbitoLectura, pausas: tuple[float, float]) -> Cobertura:
    previa = cargar_cobertura(ambito)
    if previa and (previa.estado == "COMPLETA" or previa.fallos_consecutivos >= 3):
        return previa
    renovar_trabajo(trabajo)
    cobertura = capturar_cobertura(
        cliente, ambito, verificar_vigencia=lambda conexion: bloquear_trabajo(conexion, trabajo),
    )
    if cobertura.estado != "COMPLETA" and cobertura.fallos_consecutivos < 3:
        demora = pausas[cobertura.fallos_consecutivos - 1]
        aplazar_trabajo(trabajo, timedelta(seconds=demora))
        raise LecturaAplazada()
    return cobertura


def _capturar(trabajo: Trabajo, auditoria: dict, ruta_fuentes: Path, pausas: tuple[float, float]) -> dict:
    org_id, auditoria_id = trabajo.org_id, trabajo.auditoria_id
    desde, hasta = auditoria["desde"], auditoria["hasta"]
    coberturas = []
    eventos = []

    def observar(estado, detalles) -> None:
        registrar_resultado_mcp(trabajo, estado, DetallesMcp.model_validate(detalles))

    with abrir_mcp(org_id, ruta_fuentes, observador=observar) as cliente:
        if set(cliente.listar_herramientas()) != {"listar_eventos", "consultar_historial"}:
            raise ErrorMcp("OPERACION_DENEGADA")
        if "crm" in auditoria["fuentes"]:
            cobertura = _leer(trabajo, cliente, AmbitoLectura(org_id, auditoria_id, "crm", "*", desde, hasta), pausas)
            coberturas.append(cobertura)
            eventos = [EventoFuente.model_validate(item) for item in cobertura.items]
        if "documental" in auditoria["fuentes"]:
            for titular in sorted({evento.identificadorFicticio for evento in eventos}):
                coberturas.append(_leer(
                    trabajo, cliente, AmbitoLectura(org_id, auditoria_id, "documental", titular, desde, hasta), pausas,
                ))
    for cobertura in coberturas:
        if cobertura.estado != "COMPLETA":
            referencia = Referencia("COBERTURA", cobertura.lectura.cobertura_id)
            registrar_evento(trabajo, "COBERTURA_PARCIAL", referencia)
            registrar_evento(trabajo, "REINTENTOS_AGOTADOS", referencia)

    # Vínculos confirmados del conjunto sintético. La consulta de fuentes se mantiene en MCP.
    vinculos = [
        asdict(VinculoOrigen(org_id, "crm", titular, titular))
        for titular in ("T-SIM-001", "T-SIM-002", "T-SIM-003")
    ] if org_id == "ORG-SIM" else []
    return {
        "orgId": org_id, "auditoriaId": auditoria_id, "motorVersion": auditoria["motor_version"],
        "politicas": auditoria["politicas"], "eventos": [e.model_dump(mode="json") for e in eventos],
        "coberturas": [asdict(c) for c in coberturas],
        "vinculos": vinculos, "fuentes": auditoria["fuentes"], "desde": desde, "hasta": hasta,
    }


def _finalizar(trabajo: Trabajo, *, snapshot=None, resultados=(), parcial=False) -> str:
    estado = ("COMPLETADA_PARCIAL" if parcial else "COMPLETADA") if snapshot else "FALLIDA"
    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        for evaluacion in resultados:
            id_evaluacion = guardar_evaluacion(conexion, trabajo, evaluacion)
            guardar_automatico(
                conexion, trabajo, "MOTOR_EJECUTADO", "OK",
                referencia=Referencia("EVALUACION", id_evaluacion), version_motor=VERSION_MOTOR,
            )
        if not resultados:
            guardar_automatico(conexion, trabajo, "MOTOR_EJECUTADO", "VACIO" if snapshot else "ERROR")
        guardar_automatico(conexion, trabajo, "TRABAJO_FINALIZADO", estado)
        clave = (trabajo.org_id, trabajo.auditoria_id)
        conexion.execute(
            "UPDATE auditorias SET estado = %s, terminada_en = clock_timestamp() WHERE org_id = %s AND auditoria_id = %s",
            (estado, *clave),
        )
        conexion.execute(
            "UPDATE trabajos_auditoria SET lease_hasta = NULL WHERE org_id = %s AND auditoria_id = %s",
            clave,
        )
        payload = {"auditoriaId": trabajo.auditoria_id, "estado": estado, "totalEvaluaciones": len(resultados),
                   "coberturaIncompleta": parcial}
        if snapshot:
            payload["snapshotId"] = str(snapshot.snapshot_id)
        guardar_evento_dominio(conexion, *clave, "AuditoriaFinalizada", payload)
    return estado


def ejecutar_trabajo(trabajo: Trabajo, ruta_fuentes: Path, *, pausas=(15.0, 30.0)) -> str:
    try:
        snapshot = cargar_snapshot(trabajo.org_id, trabajo.auditoria_id)
        if snapshot is None:
            auditoria = cargar_auditoria(trabajo.org_id, trabajo.auditoria_id)
            documento = _capturar(trabajo, auditoria, ruta_fuentes, pausas)
            snapshot = sellar_snapshot(trabajo, documento)
        if (snapshot.contenido["orgId"], snapshot.contenido["auditoriaId"]) != (trabajo.org_id, trabajo.auditoria_id):
            raise IntegridadSnapshot("El alcance del snapshot no coincide con el trabajo.")
        resultados, parcial = evaluar_snapshot(snapshot.contenido)
        return _finalizar(trabajo, snapshot=snapshot, resultados=resultados, parcial=parcial)
    except LecturaAplazada:
        return "REPROGRAMADO"
    except (ErrorMcp, IntegridadSnapshot, VersionNoDisponible, ValueError):
        return _finalizar(trabajo)
    except TrabajoPerdido:
        return "INTERRUMPIDO"
