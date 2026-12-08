"""Publicación durable y entrega con acuse de finalizaciones a BC-06."""

from psycopg.types.json import Jsonb

from ..persistencia import transaccion


def guardar_evento_dominio(conexion, org_id: str, auditoria_id: str, tipo: str, payload: dict) -> None:
    version = {"AuditoriaSolicitada": 1, "AuditoriaFinalizada": 2}[tipo]
    conexion.execute(
        """
        INSERT INTO outbox_auditoria (org_id, agregado_id, tipo, version_agregado, correlacion_id, payload)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (org_id, auditoria_id, tipo, version, auditoria_id, Jsonb(payload)),
    )


def entregar_finalizacion(consumir) -> bool:
    with transaccion() as conexion:
        evento = conexion.execute(
            """
            SELECT evento_id, org_id, agregado_id FROM outbox_auditoria
            WHERE tipo = 'AuditoriaFinalizada' AND entregado_en IS NULL
            ORDER BY ocurrido_en, evento_id LIMIT 1 FOR NO KEY UPDATE SKIP LOCKED
            """
        ).fetchone()
        if evento is None:
            return False
        consumir(*evento)
        conexion.execute(
            "UPDATE outbox_auditoria SET entregado_en = clock_timestamp() WHERE evento_id = %s",
            (evento[0],),
        )
        return True
