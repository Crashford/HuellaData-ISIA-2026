"""Orquesta P1 en el servidor desde un trabajo y unas versiones persistidas."""

from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from ..autorizaciones.historial import DecisionAutorizacion, Revocacion, VersionAutorizacion, resolver_autorizacion
from ..cumplimiento.politicas import Excepcion, Politica, Regla
from ..identidad.modelo import VinculoOrigen, correlacionar
from ..integraciones.cliente_mcp import ErrorMcp, abrir_mcp
from ..integraciones.cobertura import AmbitoLectura, Cobertura, capturar_cobertura, cargar_cobertura
from ..integraciones.modelo import EventoFuente, EventoTratamiento, RegistroDocumental
from ..persistencia import transaccion
from .motor import VERSION_MOTOR, evaluar
from .outbox import guardar_evento_dominio
from .registro import DetallesMcp, Referencia, guardar_automatico, registrar_evento, registrar_resultado_mcp
from .snapshot import IntegridadSnapshot, cargar_snapshot, guardar_evaluacion, sellar_snapshot
from .trabajos import (
    Trabajo, TrabajoPerdido, aplazar_trabajo, bloquear_trabajo, cargar_auditoria, renovar_trabajo,
)


class LecturaAplazada(Exception):
    pass


def _cobertura(documento: dict) -> Cobertura:
    datos = documento["lectura"]
    ambito = AmbitoLectura(
        datos["org_id"], datos["auditoria_id"], datos["fuente_id"], datos["ambito"],
        datetime.fromisoformat(datos["desde"]), datetime.fromisoformat(datos["hasta"]),
    )
    expira = documento["evidencia_expira_en"]
    return Cobertura(
        ambito, documento["estado"], documento["cursor_confirmado"], documento["intentos"],
        documento["error_codigo"], tuple(documento["items"]),
        datetime.fromisoformat(expira) if expira else None, documento["fallos_consecutivos"],
    )


def _politica(documento: dict) -> Politica:
    excepciones = tuple(
        Excepcion(
            frozenset(e["finalidades"]), datetime.fromisoformat(e["desde"]), datetime.fromisoformat(e["hasta"]),
            e["justificacion"], e["evidencia_id"], e["aprobado_por"],
            datetime.fromisoformat(e["aprobada_en"]) if e["aprobada_en"] else None,
        )
        for e in documento["excepciones"]
    )
    return Politica(
        documento["org_id"], documento["politica_id"], documento["version"],
        datetime.fromisoformat(documento["desde"]), datetime.fromisoformat(documento["hasta"]),
        tuple(Regla(**r) for r in documento["reglas"]), documento["precedencia_version"], excepciones,
    )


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


def _autorizacion(evento: EventoTratamiento, titular: str | None, documentos: tuple[Cobertura, ...]):
    if titular is None:
        return DecisionAutorizacion(False, True, ())
    versiones, revocaciones = [], []
    for cobertura in documentos:
        if cobertura.lectura.fuente_id != "documental" or cobertura.lectura.ambito != evento.identificador_ficticio:
            continue
        for item in cobertura.items:
            r = RegistroDocumental.model_validate(item)
            if r.tipo == "AUTORIZACION":
                versiones.append(VersionAutorizacion(
                    r.id, titular, 1, frozenset(r.finalidades), r.desde, r.hasta, r.evidencia.evidencia_id,
                ))
            elif r.tipo == "REVOCACION" and r.efectivaDesde is not None:
                revocaciones.append(Revocacion(r.id, r.efectivaDesde, frozenset(r.finalidades), r.evidencia.evidencia_id))
            else:
                return DecisionAutorizacion(False, True, (r.evidencia.evidencia_id,))
    return resolver_autorizacion(titular, evento.finalidad, evento.instante, tuple(versiones), tuple(revocaciones))


def _evaluar_snapshot(documento: dict):
    if documento["motorVersion"] != VERSION_MOTOR:
        raise IntegridadSnapshot("La versión del motor del snapshot no está disponible.")
    org_id = documento["orgId"]
    politicas = tuple(_politica(p) for p in documento["politicas"])
    coberturas = tuple(_cobertura(c) for c in documento["coberturas"])
    vinculos = tuple(VinculoOrigen(**v) for v in documento["vinculos"])
    resultados = []
    for item in documento["eventos"]:
        evento = EventoTratamiento.desde_fuente(org_id, EventoFuente.model_validate(item))
        identidad = correlacionar(org_id, evento.fuente_id, evento.identificador_ficticio, vinculos)
        autorizacion = _autorizacion(evento, identidad.titular_id, coberturas)
        reglas = sorted({r.id_rn for politica in politicas for r in politica.reglas}) or ["RN-02"]
        resultados.extend(
            evaluar(documento["auditoriaId"], evento, identidad, autorizacion, coberturas, politicas, id_rn=regla)
            for regla in reglas
        )
    parcial = (
        set(documento["fuentes"]) != {"crm", "documental"}
        or any(c.estado != "COMPLETA" for c in coberturas)
    )
    return resultados, parcial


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
        resultados, parcial = _evaluar_snapshot(snapshot.contenido)
        return _finalizar(trabajo, snapshot=snapshot, resultados=resultados, parcial=parcial)
    except LecturaAplazada:
        return "REPROGRAMADO"
    except (ErrorMcp, IntegridadSnapshot, ValueError):
        return _finalizar(trabajo)
    except TrabajoPerdido:
        return "INTERRUMPIDO"
