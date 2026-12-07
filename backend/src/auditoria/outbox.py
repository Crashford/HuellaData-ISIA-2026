"""Publicación durable de eventos para el futuro consumidor de hallazgos."""

from psycopg.types.json import Jsonb


def guardar_evento_dominio(conexion, org_id: str, auditoria_id: str, tipo: str, payload: dict) -> None:
    version = {"AuditoriaSolicitada": 1, "AuditoriaFinalizada": 2}[tipo]
    conexion.execute(
        """
        INSERT INTO outbox_auditoria (org_id, agregado_id, tipo, version_agregado, correlacion_id, payload)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (org_id, auditoria_id, tipo, version, auditoria_id, Jsonb(payload)),
    )
