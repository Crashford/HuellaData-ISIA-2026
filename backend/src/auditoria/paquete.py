"""Acceso autorizado al snapshot sellado y a su ventana efectiva."""

from datetime import datetime
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, ValidationError

from ..configuracion import Categoria, PlazoPendiente, Retencion, ahora_utc, en_utc
from ..persistencia import transaccion
from ..seguridad import ErrorAcceso, Sesion, recurso_en_organizacion
from .canonico import huella
from .snapshot import ESQUEMA_VERSION, IntegridadSnapshot, Snapshot, cargar_snapshot
from .trabajos import cargar_auditoria


class Paquete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    esquemaVersion: StrictInt
    auditoriaId: str
    snapshotId: UUID
    expiraEn: AwareDatetime | None
    digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    snapshot: dict


def _vencimiento_efectivo(auditoria: dict, snapshot: Snapshot) -> datetime | None:
    fechas = [snapshot.expira_en]
    coberturas_con_evidencia = [c for c in snapshot.contenido["coberturas"] if c["items"]]
    if coberturas_con_evidencia:
        fechas.extend(
            datetime.fromisoformat(c["evidencia_expira_en"])
            for c in coberturas_con_evidencia if c["evidencia_expira_en"] is not None
        )
        with transaccion() as conexion:
            fechas.append(conexion.execute(
                """
                SELECT min(evidencia_expira_en) FROM coberturas
                WHERE org_id = %s AND auditoria_id = %s AND items <> '[]'::jsonb
                """,
                (auditoria["org_id"], auditoria["auditoria_id"]),
            ).fetchone()[0])
    retencion = Retencion.desde_entorno()
    categorias = [Categoria.SNAPSHOTS]
    if coberturas_con_evidencia:
        categorias.append(Categoria.EVIDENCIAS)
    if auditoria["terminada_en"] is not None:
        for categoria in categorias:
            try:
                fechas.append(retencion.vencimiento(categoria, auditoria["terminada_en"]))
            except PlazoPendiente:
                continue
    return min((en_utc(f) for f in fechas if f is not None), default=None)


def cargar_paquete(auditor: Sesion, auditoria_id: str) -> tuple[dict, Paquete]:
    auditoria = recurso_en_organizacion(auditor, auditoria_id, cargar_auditoria)
    snapshot = None
    if auditoria["estado"] in {"COMPLETADA", "COMPLETADA_PARCIAL"}:
        try:
            snapshot = cargar_snapshot(auditor.org_id, auditoria_id)
        except IntegridadSnapshot:
            pass
    if snapshot is None or (snapshot.contenido.get("orgId"), snapshot.contenido.get("auditoriaId")) != (
        auditor.org_id, auditoria_id,
    ):
        raise ErrorAcceso(409, "PAQUETE_NO_DISPONIBLE", "La auditoría no tiene un snapshot sellado válido.")
    vencimiento = _vencimiento_efectivo(auditoria, snapshot)
    if vencimiento is not None and ahora_utc() >= vencimiento:
        raise ErrorAcceso(410, "PAQUETE_EXPIRADO", "Venció el snapshot o la evidencia necesaria.")
    return auditoria, Paquete(
        esquemaVersion=ESQUEMA_VERSION, auditoriaId=auditoria_id, snapshotId=snapshot.snapshot_id,
        expiraEn=vencimiento, digest=snapshot.digest, snapshot=snapshot.contenido,
    )


def comprobar_paquete(enviado: dict, retenido: Paquete) -> None:
    try:
        paquete = Paquete.model_validate(enviado)
        mismo = (
            paquete.esquemaVersion == retenido.esquemaVersion
            and paquete.auditoriaId == retenido.auditoriaId
            and paquete.snapshotId == retenido.snapshotId
            and compare_digest(paquete.digest, retenido.digest)
            and compare_digest(huella(paquete.snapshot), retenido.digest)
        )
        if mismo:
            return
    except (ValidationError, ValueError, TypeError, OverflowError):
        pass
    raise ErrorAcceso(422, "PAQUETE_ALTERADO", "El paquete no coincide con el sello retenido.")
