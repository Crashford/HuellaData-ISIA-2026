"""Orquesta P1 en el servidor desde un trabajo y unas versiones persistidas."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta
import os
from pathlib import Path

from ..autorizaciones.extraccion import FINALIDADES_EXTRAIBLES, error_extraccion, validar_extraccion
from ..identidad.modelo import VinculoOrigen
from ..integraciones.cliente_mcp import HERRAMIENTAS, ErrorMcp, abrir_mcp
from ..integraciones.extraccion_gemini import ErrorExtraccion, ExtractorGemini
from ..integraciones.cobertura import AmbitoLectura, Cobertura, capturar_cobertura, cargar_cobertura
from ..integraciones.modelo import DocumentoReferencia, EventoFuente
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


def _concurrencia() -> int:
    valor = int(os.environ.get("HUELLADATA_EXTRACCION_CONCURRENCIA", "4"))
    if not 1 <= valor <= 16:
        raise ValueError("HUELLADATA_EXTRACCION_CONCURRENCIA debe estar entre 1 y 16.")
    return valor


def _referencias_documentales(coberturas: list[Cobertura]) -> list[DocumentoReferencia]:
    vistas = {}
    for cobertura in coberturas:
        if cobertura.lectura.fuente_id != "documental" or cobertura.estado != "COMPLETA":
            continue
        for item in cobertura.items:
            if item.get("tipo") == "DOCUMENTO":
                referencia = DocumentoReferencia.model_validate(item)
                vistas.setdefault(referencia.id, referencia)
    return [vistas[clave] for clave in sorted(vistas)]


def _extraer_documentos(cliente, referencias: list[DocumentoReferencia], extractor) -> list[dict]:
    """Lee cada documento por MCP, extrae en paralelo y descarta el texto.

    El resultado conserva solo los campos validados, las citas que los respaldan y,
    ante un fallo técnico, un código interno. Nunca el cuerpo del proveedor.
    """
    modelo = getattr(extractor, "modelo", None)
    leidos, resultados = [], {}
    for referencia in referencias:
        try:
            leidos.append(cliente.leer_documento(referencia.id))
        except ErrorMcp as error:
            resultados[referencia.id] = error_extraccion(referencia.id, referencia.paginas, error.codigo, modelo=modelo)

    def extraer(documento):
        try:
            salida = extractor.extraer(documento, FINALIDADES_EXTRAIBLES)
        except ErrorExtraccion as error:
            return error_extraccion(documento.documentoId, len(documento.paginas), error.codigo, modelo=modelo)
        return validar_extraccion(documento, salida, modelo=modelo)

    if leidos:
        with ThreadPoolExecutor(max_workers=min(_concurrencia(), len(leidos))) as hilos:
            for resultado in hilos.map(extraer, leidos):
                resultados[resultado["documentoId"]] = resultado
    return [resultados[clave] for clave in sorted(resultados)]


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


def _capturar(trabajo: Trabajo, auditoria: dict, ruta_fuentes: Path, pausas: tuple[float, float], extractor) -> dict:
    org_id, auditoria_id = trabajo.org_id, trabajo.auditoria_id
    desde, hasta = auditoria["desde"], auditoria["hasta"]
    coberturas = []
    eventos = []
    extracciones = []

    def observar(estado, detalles) -> None:
        registrar_resultado_mcp(trabajo, estado, DetallesMcp.model_validate(detalles))

    with abrir_mcp(org_id, ruta_fuentes, observador=observar) as cliente:
        if set(cliente.listar_herramientas()) != HERRAMIENTAS:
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
            referencias = _referencias_documentales(coberturas)
            if referencias:
                extracciones = _extraer_documentos(cliente, referencias, extractor)
                renovar_trabajo(trabajo)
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
    documento = {
        "orgId": org_id, "auditoriaId": auditoria_id, "motorVersion": auditoria["motor_version"],
        "politicas": auditoria["politicas"], "eventos": [e.model_dump(mode="json") for e in eventos],
        "coberturas": [asdict(c) for c in coberturas],
        "vinculos": vinculos, "fuentes": auditoria["fuentes"], "desde": desde, "hasta": hasta,
    }
    if extracciones:
        documento["extracciones"] = extracciones
    return documento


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


def ejecutar_trabajo(trabajo: Trabajo, ruta_fuentes: Path, *, pausas=(15.0, 30.0), extractor=None) -> str:
    try:
        snapshot = cargar_snapshot(trabajo.org_id, trabajo.auditoria_id)
        if snapshot is None:
            auditoria = cargar_auditoria(trabajo.org_id, trabajo.auditoria_id)
            documento = _capturar(trabajo, auditoria, ruta_fuentes, pausas, extractor or ExtractorGemini())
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
