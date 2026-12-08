"""Lectura y revisión HTTP de hallazgos de la organización del auditor."""

from uuid import UUID

from fastapi import APIRouter

from ..auditoria.trabajos import cargar_auditoria
from ..paginacion import Paginacion
from ..seguridad import Auditor, error_recurso, recurso_en_organizacion
from .recomendaciones import (
    SolicitudRecomendacion,
    generar_recomendacion,
    listar_recomendaciones,
)
from .revision import SolicitudRevision, guardar_revision, listar_hallazgos

router = APIRouter(prefix="/hallazgos")


def _parsear_uuid(valor: str) -> UUID:
    try:
        return UUID(valor)
    except ValueError:
        raise error_recurso() from None


@router.get("")
def consultar(auditoriaId: str, auditor: Auditor, pagina: Paginacion) -> dict:
    recurso_en_organizacion(auditor, auditoriaId, cargar_auditoria)
    filas = listar_hallazgos(auditor.org_id, auditoriaId, limite=pagina.limite + 1, desde=pagina.desde)
    return pagina.respuesta("hallazgos", filas)


@router.post("/{hallazgo_id}/revisiones", status_code=201)
def revisar(hallazgo_id: str, datos: SolicitudRevision, auditor: Auditor) -> dict:
    return guardar_revision(auditor, _parsear_uuid(hallazgo_id), datos)


@router.post("/{hallazgo_id}/recomendaciones", status_code=201)
def recomendar(hallazgo_id: str, datos: SolicitudRecomendacion, auditor: Auditor) -> dict:
    return generar_recomendacion(auditor, _parsear_uuid(hallazgo_id), datos)


@router.get("/{hallazgo_id}/recomendaciones")
def consultar_recomendaciones(hallazgo_id: str, auditor: Auditor, pagina: Paginacion) -> dict:
    filas = listar_recomendaciones(
        auditor.org_id, _parsear_uuid(hallazgo_id), limite=pagina.limite + 1, desde=pagina.desde,
    )
    return pagina.respuesta("recomendaciones", filas)
