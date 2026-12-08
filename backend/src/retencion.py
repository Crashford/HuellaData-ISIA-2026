"""Limpieza física por categoría de retención con conservación del historial vigente (T027)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .configuracion import Categoria, PlazoPendiente, Retencion, ahora_utc, en_utc
from .persistencia import transaccion

PLAZOS_APROBADOS: dict[Categoria, timedelta] = {
    Categoria.LOGS: timedelta(days=30),
    Categoria.EVIDENCIAS: timedelta(days=90),
    Categoria.SNAPSHOTS: timedelta(days=90),
    Categoria.HISTORIAL: timedelta(days=365),
}


@dataclass(frozen=True)
class ResultadoLimpieza:
    logs_eliminados: int
    evidencias_eliminadas: int
    snapshots_eliminados: int
    revisiones_marcadas_expiradas: int
    historial_eliminado: int


def _corte_categoria(retencion: Retencion, categoria: Categoria, ahora: datetime) -> datetime | None:
    try:
        duracion = retencion.vencimiento(categoria, ahora) - ahora
    except PlazoPendiente:
        return None
    return ahora - duracion


def ejecutar_limpieza(
    retencion: Retencion,
    *,
    ahora: datetime | None = None,
) -> ResultadoLimpieza:
    """Elimina físicamente registros vencidos por categoría y marca evidencias expiradas en el historial."""
    instante = en_utc(ahora if ahora is not None else ahora_utc())
    logs_eliminados = 0
    evidencias_eliminadas = 0
    snapshots_eliminados = 0
    revisiones_marcadas = 0
    historial_eliminado = 0

    with transaccion() as conexion:
        corte_logs = _corte_categoria(retencion, Categoria.LOGS, instante)
        if corte_logs is not None:
            logs_eliminados = conexion.execute(
                "DELETE FROM eventos_ejecucion WHERE fecha_hora <= %s",
                (corte_logs,),
            ).rowcount

        corte_evidencias = _corte_categoria(retencion, Categoria.EVIDENCIAS, instante)
        if corte_evidencias is not None:
            afectadas = conexion.execute(
                """
                UPDATE coberturas c
                SET items = '[]'::jsonb, evidencias_eliminadas_en = %s
                FROM auditorias a
                WHERE a.org_id = c.org_id AND a.auditoria_id = c.auditoria_id
                  AND c.evidencias_eliminadas_en IS NULL
                  AND (
                      (c.evidencia_expira_en IS NOT NULL AND c.evidencia_expira_en <= %s)
                      OR (a.terminada_en IS NOT NULL AND a.terminada_en <= %s)
                  )
                RETURNING c.org_id, c.auditoria_id
                """,
                (instante, instante, corte_evidencias),
            ).fetchall()
            evidencias_eliminadas = len(afectadas)
            for org_id, auditoria_id in set(afectadas):
                revisiones_marcadas += conexion.execute(
                    """
                    UPDATE revisiones_hallazgo r
                    SET evidencias_expiradas = true
                    FROM hallazgos h
                    WHERE r.org_id = h.org_id AND r.hallazgo_id = h.hallazgo_id
                      AND h.org_id = %s AND h.auditoria_id = %s
                      AND NOT r.evidencias_expiradas
                    """,
                    (org_id, auditoria_id),
                ).rowcount

        corte_snapshots = _corte_categoria(retencion, Categoria.SNAPSHOTS, instante)
        if corte_snapshots is not None:
            vencidos = conexion.execute(
                """
                SELECT s.org_id, s.auditoria_id
                FROM snapshots_auditoria s
                JOIN auditorias a ON a.org_id = s.org_id AND a.auditoria_id = s.auditoria_id
                WHERE (s.expira_en IS NOT NULL AND s.expira_en <= %s)
                   OR s.sellado_en <= %s
                   OR (a.terminada_en IS NOT NULL AND a.terminada_en <= %s)
                """,
                (instante, corte_snapshots, corte_snapshots),
            ).fetchall()
            for org_id, auditoria_id in vencidos:
                conexion.execute(
                    "DELETE FROM reproducciones_auditoria WHERE org_id = %s AND auditoria_id = %s",
                    (org_id, auditoria_id),
                )
                snapshots_eliminados += conexion.execute(
                    "DELETE FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s",
                    (org_id, auditoria_id),
                ).rowcount

        corte_historial = _corte_categoria(retencion, Categoria.HISTORIAL, instante)
        if corte_historial is not None:
            hallazgos_vencidos = conexion.execute(
                """
                SELECT h.org_id, h.hallazgo_id
                FROM hallazgos h
                JOIN auditorias a ON a.org_id = h.org_id AND a.auditoria_id = h.auditoria_id
                WHERE a.terminada_en IS NOT NULL AND a.terminada_en <= %s
                  AND NOT EXISTS (
                      SELECT 1 FROM revisiones_hallazgo r
                      WHERE r.org_id = h.org_id AND r.hallazgo_id = h.hallazgo_id
                        AND r.instante > %s
                  )
                """,
                (corte_historial, corte_historial),
            ).fetchall()
            for org_id, hallazgo_id in hallazgos_vencidos:
                conexion.execute(
                    "DELETE FROM outbox_hallazgos WHERE org_id = %s AND agregado_id = %s",
                    (org_id, hallazgo_id),
                )
                conexion.execute(
                    "DELETE FROM recomendaciones_hallazgo WHERE org_id = %s AND hallazgo_id = %s",
                    (org_id, hallazgo_id),
                )
                conexion.execute(
                    "DELETE FROM revisiones_hallazgo WHERE org_id = %s AND hallazgo_id = %s",
                    (org_id, hallazgo_id),
                )
                historial_eliminado += conexion.execute(
                    "DELETE FROM hallazgos WHERE org_id = %s AND hallazgo_id = %s",
                    (org_id, hallazgo_id),
                ).rowcount

    return ResultadoLimpieza(
        logs_eliminados=logs_eliminados,
        evidencias_eliminadas=evidencias_eliminadas,
        snapshots_eliminados=snapshots_eliminados,
        revisiones_marcadas_expiradas=revisiones_marcadas,
        historial_eliminado=historial_eliminado,
    )
