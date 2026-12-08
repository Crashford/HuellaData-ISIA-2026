"""Proyección idempotente y decisiones humanas de BC-06."""

from typing import Annotated, Literal
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..auditoria.motor import Estado
from ..auditoria.snapshot import listar_evaluaciones
from ..persistencia import transaccion
from ..seguridad import ErrorAcceso, Sesion, error_recurso

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
ReferenciaEvidencia = Annotated[str, StringConstraints(min_length=1, max_length=255)]


class SolicitudRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    versionEsperada: Annotated[int, Field(strict=True, ge=1, le=2147483647)]
    decision: Literal["REVISAR", "CERRAR"]
    motivo: Texto
    evidenciaIds: Annotated[list[ReferenciaEvidencia], Field(min_length=1, max_length=100)]
    riesgoFinal: Texto | None = None
    accionPropuesta: Texto | None = None


CAMPOS_REVISION = """
    r.revision_id AS "revisionId", r.hallazgo_id AS "hallazgoId", r.decision, r.motivo,
    r.actor_id AS "actorId", r.instante, r.evidencia_ids AS "evidenciaIds",
    r.riesgo_final AS "riesgoFinal", r.accion_propuesta AS "accionPropuesta",
    r.evidencias_expiradas AS "evidenciasExpiradas", r.version
"""


def proyectar_finalizacion(evento_id: UUID, org_id: str, auditoria_id: str) -> int:
    with transaccion() as conexion:
        acuse = conexion.execute(
            """
            INSERT INTO finalizaciones_procesadas (evento_id)
            SELECT evento_id FROM outbox_auditoria WHERE evento_id = %s AND org_id = %s
                AND agregado_id = %s AND tipo = 'AuditoriaFinalizada'
            ON CONFLICT DO NOTHING RETURNING evento_id
            """,
            (evento_id, org_id, auditoria_id),
        ).fetchone()
        if acuse is None:
            return 0
        creados = 0
        for evaluacion in listar_evaluaciones(org_id, auditoria_id):
            if evaluacion["estado"] == Estado.POSIBLE_INCONSISTENCIA:
                creados += conexion.execute(
                    """
                    INSERT INTO hallazgos (org_id, auditoria_id, evaluacion_id)
                    VALUES (%s, %s, %s) ON CONFLICT (evaluacion_id) DO NOTHING
                    """,
                    (org_id, auditoria_id, evaluacion["evaluacion_id"]),
                ).rowcount
        return creados


def listar_hallazgos(org_id: str, auditoria_id: str, *, limite: int, desde: int) -> list[dict]:
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        hallazgos = cursor.execute(
            """
            SELECT hallazgo_id AS "hallazgoId", evaluacion_id AS "evaluacionId", estado, version
            FROM hallazgos WHERE org_id = %s AND auditoria_id = %s
            ORDER BY hallazgo_id LIMIT %s OFFSET %s
            """,
            (org_id, auditoria_id, limite, desde),
        ).fetchall()
        revisiones = cursor.execute(
            f"""
            SELECT {CAMPOS_REVISION} FROM revisiones_hallazgo r
            WHERE r.org_id = %s AND r.hallazgo_id = ANY(%s) ORDER BY r.hallazgo_id, r.version
            """,
            (org_id, [h["hallazgoId"] for h in hallazgos]),
        ).fetchall()
    por_id = {h["hallazgoId"]: h for h in hallazgos}
    for h in hallazgos:
        h["revisiones"] = []
    for revision in revisiones:
        hallazgo = por_id[revision["hallazgoId"]]
        if revision["version"] <= hallazgo["version"]:
            hallazgo["revisiones"].append(_revision_publica(revision))
    return hallazgos


def _revision_publica(revision: dict) -> dict:
    return {
        k: v for k, v in revision.items()
        if v is not None and not (k == "evidenciasExpiradas" and v is False)
    }


def guardar_revision(sesion: Sesion, hallazgo_id: UUID, entrada: SolicitudRevision) -> dict:
    if sesion.rol != "AUDITOR":
        raise ErrorAcceso(403, "ROL_INSUFICIENTE", "Se requiere el rol de auditor.")
    clave = (sesion.org_id, hallazgo_id)
    evidencias = sorted(set(entrada.evidenciaIds))
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        hallazgo = cursor.execute(
            """
            SELECT h.estado, h.version, h.evaluacion_id, h.auditoria_id, e.evidencia_ids
            FROM hallazgos h JOIN evaluaciones_auditoria e ON e.org_id = h.org_id
                AND e.auditoria_id = h.auditoria_id AND e.evaluacion_id = h.evaluacion_id
            WHERE h.org_id = %s AND h.hallazgo_id = %s FOR UPDATE OF h
            """,
            clave,
        ).fetchone()
        if hallazgo is None:
            raise error_recurso()
        if hallazgo["version"] != entrada.versionEsperada:
            raise ErrorAcceso(409, "VERSION_DESACTUALIZADA", "La versión del hallazgo cambió.")
        if hallazgo["estado"] == "CERRADO":
            raise ErrorAcceso(409, "HALLAZGO_CERRADO", "El hallazgo ya está cerrado.")
        if not set(evidencias).issubset(hallazgo["evidencia_ids"]):
            raise ErrorAcceso(422, "EVIDENCIA_INVALIDA", "La evidencia debe pertenecer a la evaluación.")
        estado = "CERRADO" if entrada.decision == "CERRAR" else "EN_REVISION"
        version = hallazgo["version"] + 1
        revision = cursor.execute(
            f"""
            INSERT INTO revisiones_hallazgo AS r (
                org_id, hallazgo_id, version, decision, motivo, actor_id, evidencia_ids,
                riesgo_final, accion_propuesta
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {CAMPOS_REVISION}
            """,
            (*clave, version, entrada.decision, entrada.motivo, sesion.actor_id, evidencias,
             entrada.riesgoFinal, entrada.accionPropuesta),
        ).fetchone()
        conexion.execute(
            "UPDATE hallazgos SET estado = %s, version = %s WHERE org_id = %s AND hallazgo_id = %s",
            (estado, version, *clave),
        )
        conexion.execute(
            """
            INSERT INTO outbox_hallazgos (org_id, agregado_id, version_agregado, correlacion_id, payload)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (*clave, version, hallazgo["auditoria_id"], Jsonb({
                "hallazgoId": str(hallazgo_id), "evaluacionId": str(hallazgo["evaluacion_id"]),
                "revisionId": str(revision["revisionId"]), "decision": entrada.decision, "estado": estado,
            })),
        )
        return {**_revision_publica(revision), "estado": estado}
