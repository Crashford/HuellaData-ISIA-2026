"""Registro operativo de auditoría, separado de la revisión humana."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, PositiveInt

from ..persistencia import transaccion
from .trabajos import Trabajo, bloquear_trabajo


@dataclass(frozen=True)
class Referencia:
    tipo: Literal["COBERTURA", "SNAPSHOT", "EVALUACION", "REPRODUCCION", "RECOMENDACION"]
    id: UUID


@dataclass(frozen=True)
class Acuse:
    evento_id: UUID
    fecha_hora: datetime
    secuencia: int


class DetallesMcp(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    metodo: Literal["initialize", "tools/list", "tools/call"]
    sesionId: UUID
    solicitudId: PositiveInt
    herramienta: Literal["listar_eventos", "consultar_historial", "leer_documento"] | None = None
    versionProtocolo: Literal["2025-11-25"]


ESTADOS_AUTOMATICOS = {
    "TRABAJO_INICIADO": {"EN_CURSO"},
    "TRABAJO_FINALIZADO": {"COMPLETADA", "COMPLETADA_PARCIAL", "FALLIDA", "INTERRUMPIDO", "REPROGRAMADO"},
    "MCP_RESULTADO": {"OK", "ERROR", "TIMEOUT", "DENEGADO"},
    "SNAPSHOT_SELLADO": {"OK"},
    "MOTOR_EJECUTADO": {"OK", "VACIO", "ERROR"},
}
ERRORES_COBERTURA = {
    "FUENTE_NO_DISPONIBLE", "TIMEOUT", "CONEXION_MCP_CERRADA", "CONSULTA_INVALIDA",
    "RESPUESTA_MCP_INVALIDA", "OPERACION_DENEGADA", "ERROR_MCP", "CURSOR_NO_AVANZA",
}


def _validar_referencia(conexion, trabajo: Trabajo, referencia: Referencia) -> None:
    tablas = {
        "COBERTURA": ("coberturas", "cobertura_id"),
        "SNAPSHOT": ("snapshots_auditoria", "snapshot_id"),
        "EVALUACION": ("evaluaciones_auditoria", "evaluacion_id"),
    }
    if referencia.tipo not in tablas or not isinstance(referencia.id, UUID):
        raise ValueError("Referencia de auditoría inválida.")
    tabla, columna = tablas[referencia.tipo]
    existe = conexion.execute(
        f"SELECT 1 FROM {tabla} WHERE org_id = %s AND auditoria_id = %s AND {columna} = %s",
        (trabajo.org_id, trabajo.auditoria_id, referencia.id),
    ).fetchone()
    if not existe:
        raise ValueError("Referencia fuera del ámbito de auditoría.")


def _guardar(
    conexion, org_id: str, auditoria_id: str, ejecucion_id: UUID, tipo: str, estado: str, origen: str, *,
    hecho: str, codigo: str | None = None, referencia: Referencia | None = None,
    detalles: dict | None = None, etapa: Literal["P1", "P2", "P3"] = "P1",
) -> Acuse:
    alcance = (org_id, auditoria_id)
    identidad = (ejecucion_id, tipo, origen, hecho)
    repetido = conexion.execute(
        """
        SELECT evento_id, fecha_hora, secuencia FROM eventos_ejecucion
        WHERE org_id = %s AND auditoria_id = %s AND ejecucion_id = %s
          AND tipo_evento = %s AND origen = %s AND hecho = %s
        """,
        (*alcance, *identidad),
    ).fetchone()
    if repetido:
        return Acuse(*repetido)
    referencia_json = (
        Jsonb({"tipo": referencia.tipo, "id": str(referencia.id)}) if referencia is not None else None
    )
    fila = conexion.execute(
        """
        INSERT INTO eventos_ejecucion (
            org_id, auditoria_id, etapa, ejecucion_id, tipo_evento, origen, hecho, estado,
            secuencia, codigo_motivo, referencia_interna, detalles
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
            (SELECT coalesce(max(secuencia), 0) + 1 FROM eventos_ejecucion
             WHERE org_id = %s AND auditoria_id = %s), %s, %s, %s)
        RETURNING evento_id, fecha_hora, secuencia
        """,
        (*alcance, etapa, *identidad, estado, *alcance, codigo, referencia_json, Jsonb(detalles or {})),
    ).fetchone()
    return Acuse(*fila)


def guardar_automatico(
    conexion, trabajo: Trabajo, tipo: str, estado: str, *,
    referencia: Referencia | None = None, mcp: DetallesMcp | None = None,
    version_motor: str | None = None,
) -> Acuse:
    """Escribe dentro de la transacción que mantiene bloqueado el trabajo."""
    if estado not in ESTADOS_AUTOMATICOS.get(tipo, set()):
        raise ValueError("Tipo o estado de evento automático inválido.")
    referencia_esperada = (
        "SNAPSHOT" if tipo == "SNAPSHOT_SELLADO" else
        "EVALUACION" if tipo == "MOTOR_EJECUTADO" and estado == "OK" else None
    )
    if (referencia.tipo if referencia else None) != referencia_esperada:
        raise ValueError("Referencia incompatible con el evento.")
    if referencia:
        _validar_referencia(conexion, trabajo, referencia)
    if (mcp is not None) != (tipo == "MCP_RESULTADO"):
        raise ValueError("Detalles MCP incompatibles con el evento.")
    if version_motor is not None and (tipo != "MOTOR_EJECUTADO" or not version_motor.isascii()
                                      or not version_motor.isdecimal() or len(version_motor) > 12):
        raise ValueError("Versión de motor inválida.")
    hecho = str(referencia.id) if referencia else tipo
    detalles = {}
    if tipo.startswith("TRABAJO_"):
        detalles = {"intento": trabajo.intento, "generacion": trabajo.generacion}
    elif mcp is not None:
        hecho = f"{mcp.sesionId}:{mcp.solicitudId}"
        detalles = mcp.model_dump(mode="json", exclude_none=True)
    elif version_motor is not None:
        detalles = {"versionMotor": version_motor}
    return _guardar(
        conexion, trabajo.org_id, trabajo.auditoria_id, trabajo.ejecucion_id, tipo, estado, "BACKEND",
        hecho=hecho, referencia=referencia, detalles=detalles,
    )


def registrar_evento(
    trabajo: Trabajo, tipo_evento: str, referencia_interna: Referencia,
) -> Acuse:
    """Registra una observación del agente sobre una cobertura ya persistida."""
    if tipo_evento not in {"COBERTURA_PARCIAL", "REINTENTOS_AGOTADOS"} or referencia_interna.tipo != "COBERTURA":
        raise ValueError("Observación de agente no admitida.")
    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        _validar_referencia(conexion, trabajo, referencia_interna)
        fila = conexion.execute(
            """
            SELECT estado, error_codigo FROM coberturas
            WHERE org_id = %s AND auditoria_id = %s AND cobertura_id = %s
            """,
            (trabajo.org_id, trabajo.auditoria_id, referencia_interna.id),
        ).fetchone()
        if fila[0] == "COMPLETA" or fila[1] not in ERRORES_COBERTURA:
            raise ValueError("La referencia no identifica un fallo de cobertura.")
        agotado = tipo_evento == "REINTENTOS_AGOTADOS"
        return _guardar(
            conexion, trabajo.org_id, trabajo.auditoria_id, trabajo.ejecucion_id,
            tipo_evento, "AGOTADO" if agotado else "PARCIAL",
            "AGENTE", hecho=str(referencia_interna.id),
            codigo="LIMITE_REINTENTOS" if agotado else fila[1], referencia=referencia_interna,
        )


def registrar_resultado_mcp(trabajo: Trabajo, estado: str, detalles: DetallesMcp) -> Acuse:
    with transaccion() as conexion:
        bloquear_trabajo(conexion, trabajo)
        return guardar_automatico(conexion, trabajo, "MCP_RESULTADO", estado, mcp=detalles)


def registrar_motor_reproducido(
    conexion, org_id: str, auditoria_id: str, reproduccion_id: UUID, version_motor: str,
) -> Acuse:
    """Escribe tras guardar la comparación mientras se mantiene el bloqueo de la auditoría."""
    return _guardar(
        conexion, org_id, auditoria_id, reproduccion_id, "MOTOR_EJECUTADO", "OK", "BACKEND",
        hecho=str(reproduccion_id), referencia=Referencia("REPRODUCCION", reproduccion_id),
        detalles={"versionMotor": version_motor}, etapa="P2",
    )


def registrar_rag_resultado(
    conexion,
    org_id: str,
    auditoria_id: str,
    ejecucion_p3_id: UUID,
    *,
    corpus_version: str,
    fragmento_ids: list[str],
    estado: Literal["OK", "VACIO", "ERROR"] = "OK",
    codigo_motivo: str | None = None,
) -> Acuse:
    """Registra el resultado de recuperación RAG en la etapa P3 sin textos completos."""
    return _guardar(
        conexion, org_id, auditoria_id, ejecucion_p3_id, "RAG_RESULTADO", estado, "BACKEND",
        hecho=f"rag:{ejecucion_p3_id}", codigo=codigo_motivo,
        detalles={"corpusVersion": corpus_version, "fragmentoIds": list(fragmento_ids)},
        etapa="P3",
    )


def registrar_genai_resultado(
    conexion,
    org_id: str,
    auditoria_id: str,
    ejecucion_p3_id: UUID,
    *,
    estado: Literal["RECOMENDADA", "ABSTENCION", "ERROR"],
    modelo_id: str | None = None,
    modelo_version: str | None = None,
    codigo_motivo: str | None = None,
    referencia: Referencia | None = None,
) -> Acuse:
    """Registra el desenlace validado o error técnico de GenAI en la etapa P3."""
    detalles: dict = {}
    if modelo_id:
        detalles["modeloId"] = modelo_id
    if modelo_version:
        detalles["modeloVersion"] = modelo_version
    return _guardar(
        conexion, org_id, auditoria_id, ejecucion_p3_id, "GENAI_RESULTADO", estado, "BACKEND",
        hecho=f"genai:{ejecucion_p3_id}", codigo=codigo_motivo, referencia=referencia,
        detalles=detalles, etapa="P3",
    )


def registrar_abstencion_p3(
    conexion,
    org_id: str,
    auditoria_id: str,
    ejecucion_p3_id: UUID,
    referencia: Referencia,
) -> Acuse:
    """Observación del agente cuando una salida validada de P3 se abstiene por soporte insuficiente."""
    if referencia.tipo != "RECOMENDACION":
        raise ValueError("La observación P3 requiere una referencia a una recomendación validada.")
    return _guardar(
        conexion, org_id, auditoria_id, ejecucion_p3_id,
        "ABSTENCION_EVIDENCIA_INSUFICIENTE", "ABSTENCION", "AGENTE",
        hecho=str(referencia.id), codigo="SOPORTE_INSUFICIENTE", referencia=referencia,
        etapa="P3",
    )


def listar_eventos(
    org_id: str, auditoria_id: str, *, etapa: str | None = None, origen: str | None = None,
    limite: int | None = None, desde: int = 0,
) -> list[dict]:
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT evento_id, auditoria_id, fecha_hora, etapa, tipo_evento, estado,
                   origen, ejecucion_id, secuencia, codigo_motivo, referencia_interna, detalles
            FROM eventos_ejecucion WHERE org_id = %s AND auditoria_id = %s
                AND (%s::text IS NULL OR etapa = %s) AND (%s::text IS NULL OR origen = %s)
            ORDER BY secuencia LIMIT %s OFFSET %s
            """,
            (org_id, auditoria_id, etapa, etapa, origen, origen, limite, desde),
        )
        return cursor.fetchall()
