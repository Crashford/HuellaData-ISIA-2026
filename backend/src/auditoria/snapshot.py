"""Sellado y persistencia de la evaluación original de una auditoría."""

from dataclasses import dataclass
from datetime import datetime
from hmac import compare_digest
import json
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..persistencia import transaccion
from .canonico import canonico, huella
from .motor import Evaluacion
from .registro import Referencia, guardar_automatico
from .trabajos import Trabajo, bloquear_trabajo

ESQUEMA_VERSION = 1


class IntegridadSnapshot(RuntimeError):
    pass


@dataclass(frozen=True)
class Snapshot:
    snapshot_id: UUID
    contenido: dict
    digest: str
    expira_en: datetime | None


def _verificar_snapshot(fila) -> Snapshot:
    snapshot_id, version, contenido, digest, expira = fila
    if version != ESQUEMA_VERSION or not compare_digest(huella(contenido), digest):
        raise IntegridadSnapshot("El contenido del snapshot no coincide con su sello.")
    return Snapshot(snapshot_id, contenido, digest, expira)


def cargar_snapshot(org_id: str, auditoria_id: str) -> Snapshot | None:
    with transaccion() as conexion:
        fila = conexion.execute(
            """
            SELECT snapshot_id, esquema_version, contenido, digest, expira_en
            FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s
            """,
            (org_id, auditoria_id),
        ).fetchone()
    return _verificar_snapshot(fila) if fila else None


def sellar_snapshot(trabajo: Trabajo, contenido: dict, expira_en: datetime | None = None) -> Snapshot:
    documento = json.loads(canonico(contenido))
    digest = huella(documento)
    clave = (trabajo.org_id, trabajo.auditoria_id)
    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        nueva = conexion.execute(
            """
            INSERT INTO snapshots_auditoria (org_id, auditoria_id, esquema_version, contenido, digest, expira_en)
            VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (org_id, auditoria_id) DO NOTHING
            RETURNING snapshot_id, esquema_version, contenido, digest, expira_en
            """,
            (*clave, ESQUEMA_VERSION, Jsonb(documento), digest, expira_en),
        ).fetchone()
        fila = nueva or conexion.execute(
            """
            SELECT snapshot_id, esquema_version, contenido, digest, expira_en
            FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s
            """,
            clave,
        ).fetchone()
        snapshot = _verificar_snapshot(fila)
        if snapshot.digest != digest:
            raise IntegridadSnapshot("La auditoría ya tiene un snapshot sellado con otras entradas.")
        if nueva:
            guardar_automatico(
                conexion, trabajo, "SNAPSHOT_SELLADO", "OK",
                referencia=Referencia("SNAPSHOT", snapshot.snapshot_id),
            )
        return snapshot


def guardar_evaluacion(conexion, trabajo: Trabajo, evaluacion: Evaluacion) -> UUID:
    bloquear_trabajo(conexion, trabajo)
    clave = (trabajo.org_id, trabajo.auditoria_id, evaluacion.evento_id, evaluacion.id_rn)
    conflicto = json.loads(canonico(evaluacion.conflicto))
    valores = (
        evaluacion.version_regla, evaluacion.estado, evaluacion.motivo,
        list(evaluacion.evidencia_ids), list(evaluacion.cobertura_ids),
        conflicto, evaluacion.riesgo_preliminar,
    )
    fila = conexion.execute(
        """
        INSERT INTO evaluaciones_auditoria (
            org_id, auditoria_id, evento_id, id_rn, version_regla, estado, motivo,
            evidencia_ids, cobertura_ids, conflicto, riesgo_preliminar
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (org_id, auditoria_id, evento_id, id_rn) DO NOTHING
        RETURNING evaluacion_id
        """,
        (*clave, *valores[:5], Jsonb(conflicto), valores[6]),
    ).fetchone()
    if fila is not None:
        return fila[0]
    existente = conexion.execute(
        """
        SELECT evaluacion_id, version_regla, estado, motivo, evidencia_ids,
               cobertura_ids, conflicto, riesgo_preliminar
        FROM evaluaciones_auditoria
        WHERE org_id = %s AND auditoria_id = %s AND evento_id = %s AND id_rn = %s
        """,
        clave,
    ).fetchone()
    if existente[1:] != valores:
        raise IntegridadSnapshot("Ya existe un resultado diferente para este evento y regla.")
    return existente[0]


def listar_evaluaciones(
    org_id: str, auditoria_id: str, *, limite: int | None = None, desde: int = 0,
) -> list[dict]:
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT evaluacion_id, evento_id, id_rn, version_regla, estado, motivo,
                   evidencia_ids, cobertura_ids, conflicto, riesgo_preliminar
            FROM evaluaciones_auditoria WHERE org_id = %s AND auditoria_id = %s ORDER BY evento_id, id_rn
            LIMIT %s OFFSET %s
            """,
            (org_id, auditoria_id, limite, desde),
        )
        return cursor.fetchall()
