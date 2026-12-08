"""Aceptación idempotente y arrendamiento transaccional del trabajo de auditoría."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..configuracion import en_utc
from ..cumplimiento.politicas import catalogo_sintetico
from ..persistencia import transaccion
from ..seguridad import ErrorAcceso, Sesion
from .canonico import canonico, huella
from .motor import VERSION_MOTOR
from .outbox import guardar_evento_dominio

ARRENDAMIENTO = timedelta(seconds=180)


class TrabajoPerdido(RuntimeError):
    """La ejecución ya no puede escribir en nombre del trabajo."""


@dataclass(frozen=True)
class Trabajo:
    org_id: str
    auditoria_id: str
    intento: int
    generacion: int
    ejecucion_id: UUID


def aceptar_auditoria(
    sesion: Sesion, clave: str, desde: datetime, hasta: datetime, fuentes: list[str]
) -> str:
    if sesion.rol != "AUDITOR":
        raise ErrorAcceso(403, "ROL_INSUFICIENTE", "Se requiere el rol de auditor.")
    desde, hasta = en_utc(desde), en_utc(hasta)
    fuentes = sorted(set(fuentes))
    clave = clave.strip()
    if not clave or len(clave) > 255 or desde >= hasta or not fuentes or set(fuentes) - {"crm", "documental"}:
        raise ValueError("Solicitud de auditoría inválida.")
    solicitud = {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "fuentes": fuentes}
    digest = huella(solicitud)
    politicas = json.loads(canonico(catalogo_sintetico(sesion.org_id)))
    id_nuevo = uuid4().hex
    with transaccion() as conexion:
        fila = conexion.execute(
            """
            INSERT INTO auditorias (org_id, auditoria_id, solicitante_id, desde, hasta, fuentes,
                clave_idempotencia, hash_peticion, estado, politicas, motor_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PENDIENTE', %s, %s)
            ON CONFLICT (org_id, clave_idempotencia) DO NOTHING RETURNING auditoria_id
            """,
            (sesion.org_id, id_nuevo, sesion.actor_id, desde, hasta, fuentes, clave, digest,
             Jsonb(politicas), VERSION_MOTOR),
        ).fetchone()
        if not fila:
            id_existente, previo = conexion.execute(
                """
                SELECT auditoria_id, hash_peticion FROM auditorias
                WHERE org_id = %s AND clave_idempotencia = %s
                """,
                (sesion.org_id, clave),
            ).fetchone()
            if previo != digest:
                raise ErrorAcceso(409, "CLAVE_REUTILIZADA", "La clave ya corresponde a otra solicitud.")
            return id_existente

        conexion.execute(
            "INSERT INTO trabajos_auditoria (org_id, auditoria_id) VALUES (%s, %s)",
            (sesion.org_id, id_nuevo),
        )
        guardar_evento_dominio(conexion, sesion.org_id, id_nuevo, "AuditoriaSolicitada", {
            **solicitud, "auditoriaId": id_nuevo, "motorVersion": VERSION_MOTOR,
            "politicaRefs": [{"id": p["politica_id"], "version": p["version"]} for p in politicas],
        })
    return id_nuevo


def cargar_auditoria(org_id: str, auditoria_id: str):
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT org_id, auditoria_id, desde, hasta, fuentes, estado, politicas, motor_version, terminada_en
            FROM auditorias WHERE org_id = %s AND auditoria_id = %s
            """,
            (org_id, auditoria_id),
        )
        return cursor.fetchone()


def reclamar_trabajo(*, duracion: timedelta = ARRENDAMIENTO) -> Trabajo | None:
    from .registro import guardar_automatico

    if duracion <= timedelta(0):
        raise ValueError("El arrendamiento debe ser positivo.")
    with transaccion(application_name="huelladata-worker") as conexion:
        fila = conexion.execute(
            """
            SELECT t.org_id, t.auditoria_id, t.intento, t.generacion, t.ejecucion_id, t.lease_hasta
            FROM trabajos_auditoria t JOIN auditorias a USING (org_id, auditoria_id)
            WHERE a.estado IN ('PENDIENTE', 'EN_CURSO') AND t.disponible_en <= clock_timestamp()
              AND (t.lease_hasta IS NULL OR t.lease_hasta <= clock_timestamp())
            ORDER BY t.disponible_en, t.auditoria_id LIMIT 1 FOR UPDATE OF t SKIP LOCKED
            """
        ).fetchone()
        if fila is None:
            return None
        org_id, id_auditoria, intento, generacion, ejecucion, lease = fila
        if lease is not None:
            guardar_automatico(
                conexion, Trabajo(org_id, id_auditoria, intento, generacion, ejecucion),
                "TRABAJO_FINALIZADO", "INTERRUMPIDO",
            )

        trabajo = Trabajo(org_id, id_auditoria, intento + 1, generacion + 1, uuid4())
        conexion.execute(
            """
            UPDATE trabajos_auditoria SET intento = %s, generacion = %s, ejecucion_id = %s,
                lease_hasta = clock_timestamp() + %s
            WHERE org_id = %s AND auditoria_id = %s
            """,
            (trabajo.intento, trabajo.generacion, trabajo.ejecucion_id, duracion, org_id, id_auditoria),
        )
        conexion.execute(
            "UPDATE auditorias SET estado = 'EN_CURSO' WHERE org_id = %s AND auditoria_id = %s",
            (org_id, id_auditoria),
        )
        guardar_automatico(conexion, trabajo, "TRABAJO_INICIADO", "EN_CURSO")
        return trabajo


def bloquear_trabajo(conexion, trabajo: Trabajo) -> None:
    fila = conexion.execute(
        """
        SELECT generacion, ejecucion_id, lease_hasta FROM trabajos_auditoria
        WHERE org_id = %s AND auditoria_id = %s FOR UPDATE
        """,
        (trabajo.org_id, trabajo.auditoria_id),
    ).fetchone()
    ahora = conexion.execute("SELECT clock_timestamp()").fetchone()[0]
    if fila is None or fila[:2] != (trabajo.generacion, trabajo.ejecucion_id) or fila[2] is None or fila[2] <= ahora:
        raise TrabajoPerdido("El arrendamiento de la ejecución ya no está vigente.")


def renovar_trabajo(trabajo: Trabajo) -> None:
    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        conexion.execute(
            """
            UPDATE trabajos_auditoria SET lease_hasta = clock_timestamp() + %s
            WHERE org_id = %s AND auditoria_id = %s
            """,
            (ARRENDAMIENTO, trabajo.org_id, trabajo.auditoria_id),
        )


def aplazar_trabajo(trabajo: Trabajo, demora: timedelta) -> None:
    from .registro import guardar_automatico

    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        guardar_automatico(conexion, trabajo, "TRABAJO_FINALIZADO", "REPROGRAMADO")
        conexion.execute(
            """
            UPDATE trabajos_auditoria SET lease_hasta = NULL, disponible_en = clock_timestamp() + %s
            WHERE org_id = %s AND auditoria_id = %s
            """,
            (demora, trabajo.org_id, trabajo.auditoria_id),
        )
