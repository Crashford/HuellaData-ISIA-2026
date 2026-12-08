"""Lectura y revisión HTTP de hallazgos de la organización del auditor."""

from uuid import UUID

from fastapi import APIRouter

from ..auditoria.trabajos import cargar_auditoria
from ..paginacion import Paginacion
from ..seguridad import Auditor, error_recurso, recurso_en_organizacion
from .revision import SolicitudRevision, guardar_revision, listar_hallazgos

router = APIRouter(prefix="/hallazgos")


@router.get("")
def consultar(auditoriaId: str, auditor: Auditor, pagina: Paginacion) -> dict:
    recurso_en_organizacion(auditor, auditoriaId, cargar_auditoria)
    filas = listar_hallazgos(auditor.org_id, auditoriaId, limite=pagina.limite + 1, desde=pagina.desde)
    return pagina.respuesta("hallazgos", filas)


@router.post("/{hallazgo_id}/revisiones", status_code=201)
def revisar(hallazgo_id: str, datos: SolicitudRevision, auditor: Auditor) -> dict:
    try:
        identificador = UUID(hallazgo_id)
    except ValueError:
        raise error_recurso() from None
    return guardar_revision(auditor, identificador, datos)
