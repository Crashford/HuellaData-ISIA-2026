"""Contrato HTTP de auditoría y reproducción."""

from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..configuracion import Categoria, PlazoPendiente, Retencion, en_utc
from ..paginacion import Paginacion
from ..persistencia import transaccion
from ..seguridad import Auditor, ErrorAcceso, recurso_en_organizacion
from .paquete import Paquete, cargar_paquete
from .registro import listar_eventos
from .reproduccion import reproducir
from .snapshot import listar_evaluaciones
from .trabajos import aceptar_auditoria, cargar_auditoria

router = APIRouter(prefix="/auditorias")


class SolicitudAuditoria(BaseModel):
    model_config = ConfigDict(extra="forbid")

    desde: AwareDatetime
    hasta: AwareDatetime
    fuentes: Annotated[list[Literal["crm", "documental"]], Field(min_length=1, max_length=100)]


@router.post("", status_code=202)
def solicitar(
    datos: SolicitudAuditoria, auditor: Auditor, respuesta: Response,
    clave: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=255)],
) -> dict:
    if auditor.org_id != "ORG-SIM":
        raise ErrorAcceso(422, "FUENTES_NO_HABILITADAS", "No hay fuentes habilitadas para la solicitud.")
    try:
        auditoria_id = aceptar_auditoria(auditor, clave, datos.desde, datos.hasta, datos.fuentes)
    except ValueError:
        raise ErrorAcceso(422, "SOLICITUD_INVALIDA", "Solicitud de auditoría inválida.") from None
    respuesta.headers["Location"] = f"/auditorias/{auditoria_id}"
    auditoria = recurso_en_organizacion(auditor, auditoria_id, cargar_auditoria)
    return {"auditoriaId": auditoria_id, "estado": auditoria["estado"]}


def _intervalo(desde, hasta) -> dict:
    return {"desde": en_utc(desde), "hasta": en_utc(hasta)}


def _coberturas(org_id: str, auditoria_id: str) -> list[dict]:
    with transaccion() as conexion:
        filas = conexion.execute(
            """
            SELECT cobertura_id, fuente_id, ambito, desde, hasta, estado, error_codigo
            FROM coberturas WHERE org_id = %s AND auditoria_id = %s ORDER BY fuente_id, ambito
            """,
            (org_id, auditoria_id),
        ).fetchall()
    return [
        {
            "coberturaId": id_cobertura, "fuenteId": fuente, "ambito": ambito,
            "requerido": _intervalo(desde, hasta), "estado": estado,
            "intervalosLeidos": [_intervalo(desde, hasta)] if estado == "COMPLETA" else [],
            **({"errorCodigo": error} if error else {}),
        }
        for id_cobertura, fuente, ambito, desde, hasta, estado, error in filas
    ]


def _evaluacion(fila: dict) -> dict:
    resultado = {
        "evaluacionId": fila["evaluacion_id"], "eventoId": fila["evento_id"], "idRN": fila["id_rn"],
        "versionRN": fila["version_regla"], "estado": fila["estado"], "motivoCodigo": fila["motivo"],
        "evidenciaIds": fila["evidencia_ids"], "coberturaIds": fila["cobertura_ids"],
    }
    if fila["riesgo_preliminar"] is not None:
        resultado["riesgoPreliminar"] = fila["riesgo_preliminar"]
    if fila["conflicto"]:
        resultado["conflicto"] = fila["conflicto"]
    return resultado


@router.get("/{auditoria_id}")
def consultar(auditoria_id: str, auditor: Auditor, pagina: Paginacion) -> dict:
    auditoria = recurso_en_organizacion(auditor, auditoria_id, cargar_auditoria)
    filas = []
    if auditoria["estado"] not in {"PENDIENTE", "EN_CURSO"}:
        filas = listar_evaluaciones(auditor.org_id, auditoria_id, limite=pagina.limite + 1, desde=pagina.desde)
    return {
        "auditoriaId": auditoria_id, "estado": auditoria["estado"],
        **_intervalo(auditoria["desde"], auditoria["hasta"]),
        "politicaRefs": [{"id": p["politica_id"], "version": p["version"]} for p in auditoria["politicas"]],
        "motorVersion": auditoria["motor_version"], "cobertura": _coberturas(auditor.org_id, auditoria_id),
        **pagina.respuesta("evaluaciones", [_evaluacion(fila) for fila in filas]),
    }


@router.get("/{auditoria_id}/trazas")
def trazas(
    auditoria_id: str, auditor: Auditor, pagina: Paginacion,
    etapa: Literal["P1", "P2", "P3"] | None = None, origen: Literal["BACKEND", "AGENTE"] | None = None,
) -> dict:
    recurso_en_organizacion(auditor, auditoria_id, cargar_auditoria)
    with transaccion() as conexion:
        primera = conexion.execute(
            "SELECT min(fecha_hora) FROM eventos_ejecucion WHERE org_id = %s AND auditoria_id = %s",
            (auditor.org_id, auditoria_id),
        ).fetchone()[0]
    if primera is not None:
        try:
            if Retencion.desde_entorno().vencido(Categoria.LOGS, primera):
                raise ErrorAcceso(410, "TRAZA_EXPIRADA", "La traza de la auditoría expiró.")
        except PlazoPendiente:
            pass
    filas = listar_eventos(
        auditor.org_id, auditoria_id, etapa=etapa, origen=origen, limite=pagina.limite + 1, desde=pagina.desde,
    )
    return pagina.respuesta("eventos", filas)


@router.get("/{auditoria_id}/paquete")
def exportar(auditoria_id: str, auditor: Auditor, respuesta: Response) -> Paquete:
    _, paquete = cargar_paquete(auditor, auditoria_id)
    respuesta.headers["Cache-Control"] = "no-store"
    return paquete


@router.post("/{auditoria_id}/reproducciones")
def ejecutar_reproduccion(auditoria_id: str, datos: dict, auditor: Auditor) -> dict:
    return reproducir(auditor, auditoria_id, datos)
