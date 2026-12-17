"""Validación de citas/aplicabilidad, persistencia y trazas de recomendaciones P3 (BC-06)."""

from http.client import HTTPException
from typing import Annotated
from urllib.error import HTTPError, URLError
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, StringConstraints

from ..auditoria.registro import (
    Referencia,
    registrar_abstencion_p3,
    registrar_genai_resultado,
    registrar_rag_resultado,
)
from ..auditoria.snapshot import cargar_snapshot
from ..cumplimiento.corpus import catalogo_acciones, fragmento_publico
from ..cumplimiento.recuperacion import recuperar_fragmentos
from ..persistencia import transaccion
from ..seguridad import ErrorAcceso, Sesion, error_recurso
from .gemini import ErrorGeneracion, inferir_recomendacion

CorpusVersionTexto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
SOPORTE_INSUFICIENTE = "SOPORTE_INSUFICIENTE"
CITAS_INVALIDAS = "CITAS_INVALIDAS"
MOTIVOS_ABSTENCION = frozenset({SOPORTE_INSUFICIENTE, CITAS_INVALIDAS})


class SolicitudRecomendacion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corpusVersion: CorpusVersionTexto


def _finalidad_evento(org_id: str, auditoria_id: str, evento_id: str) -> str:
    snapshot = cargar_snapshot(org_id, auditoria_id)
    if snapshot is None:
        return ""
    for evento in snapshot.contenido.get("eventos", ()):
        if evento.get("eventoId") == evento_id:
            return str(evento.get("finalidad") or "")
    return ""


def _es_aplicable(fragmento: dict, contexto: dict, codigo_accion: str) -> bool:
    if fragmento.get("tipo") != "POLITICA":
        return False
    finalidad = str(contexto.get("finalidad") or "").upper()
    id_rn = contexto.get("idRN")
    for regla in fragmento.get("aplicabilidad") or ():
        if (
            regla.get("idRN") == id_rn
            and str(regla.get("finalidad") or "").upper() == finalidad
            and regla.get("codigoAccion") == codigo_accion
        ):
            return True
    return False


def _validar_salida(
    salida: dict,
    fragmentos: list[dict],
    contexto: dict,
    acciones: dict[str, str],
) -> tuple[str, list[dict], str | None]:
    estado_raw = salida.get("estado")
    if estado_raw == "ABSTENCION":
        valor = salida.get("motivoCodigo")
        motivo = valor.strip() if isinstance(valor, str) else None
        if motivo not in MOTIVOS_ABSTENCION:
            motivo = SOPORTE_INSUFICIENTE
        return "ABSTENCION", [], motivo
    if estado_raw != "RECOMENDADA":
        return "ABSTENCION", [], SOPORTE_INSUFICIENTE

    afirmaciones_raw = salida.get("afirmaciones")
    if not isinstance(afirmaciones_raw, list) or not afirmaciones_raw:
        return "ABSTENCION", [], SOPORTE_INSUFICIENTE

    por_id = {f["fragmentoId"]: f for f in fragmentos}

    # 1. Comprobación de pertenencia al corpus recuperado y literalidad del extracto.
    for afirmacion in afirmaciones_raw:
        if not isinstance(afirmacion, dict):
            return "ABSTENCION", [], CITAS_INVALIDAS
        citas = afirmacion.get("citas")
        if not isinstance(citas, list) or not citas:
            return "ABSTENCION", [], CITAS_INVALIDAS
        for cita in citas:
            if not isinstance(cita, dict):
                return "ABSTENCION", [], CITAS_INVALIDAS
            fid = cita.get("fragmentoId")
            extracto = cita.get("extracto")
            if (
                not isinstance(fid, str)
                or fid not in por_id
                or not isinstance(extracto, str)
                or not extracto.strip()
                or extracto not in por_id[fid]["textoMinimizado"]
            ):
                return "ABSTENCION", [], CITAS_INVALIDAS

    # 2. Comprobación del catálogo de acciones y aplicabilidad de la pauta citada.
    publicadas: list[dict] = []
    for afirmacion in afirmaciones_raw:
        codigo = afirmacion.get("codigoAccion")
        if not isinstance(codigo, str) or codigo not in acciones:
            return "ABSTENCION", [], SOPORTE_INSUFICIENTE
        citas = afirmacion["citas"]
        respaldada = any(
            _es_aplicable(por_id[c["fragmentoId"]], contexto, codigo)
            for c in citas
        )
        if not respaldada:
            return "ABSTENCION", [], SOPORTE_INSUFICIENTE
        publicadas.append({
            "codigoAccion": codigo,
            "texto": acciones[codigo],
            "citas": [
                {"fragmentoId": c["fragmentoId"], "extracto": c["extracto"]}
                for c in citas
            ],
        })

    return "RECOMENDADA", publicadas, None


def _recomendacion_publica(fila: dict) -> dict:
    salida = {
        "ejecucionP3Id": str(fila["ejecucionP3Id"]),
        "corpusVersion": fila["corpusVersion"],
        "estado": fila["estado"],
        "afirmaciones": fila["afirmaciones"],
        "fragmentosRecuperados": fila["fragmentosRecuperados"],
        "modeloId": fila["modeloId"],
        "modeloVersion": fila["modeloVersion"],
    }
    if fila.get("motivoCodigo") is not None:
        salida["motivoCodigo"] = fila["motivoCodigo"]
    return salida


def _cargar_contexto_hallazgo(org_id: str, hallazgo_id: UUID) -> dict:
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        fila = cursor.execute(
            """
            SELECT h.estado, h.auditoria_id, h.evaluacion_id,
                   e.evento_id, e.id_rn, e.motivo
            FROM hallazgos h
            JOIN evaluaciones_auditoria e
              ON e.org_id = h.org_id AND e.auditoria_id = h.auditoria_id AND e.evaluacion_id = h.evaluacion_id
            WHERE h.org_id = %s AND h.hallazgo_id = %s
            """,
            (org_id, hallazgo_id),
        ).fetchone()
    if fila is None:
        raise error_recurso()
    return fila


def generar_recomendacion(
    sesion: Sesion,
    hallazgo_id: UUID,
    entrada: SolicitudRecomendacion,
) -> dict:
    if sesion.rol != "AUDITOR":
        raise ErrorAcceso(403, "ROL_INSUFICIENTE", "Se requiere el rol de auditor.")

    datos_hallazgo = _cargar_contexto_hallazgo(sesion.org_id, hallazgo_id)
    if datos_hallazgo["estado"] == "CERRADO":
        raise ErrorAcceso(409, "HALLAZGO_CERRADO", "El hallazgo ya está cerrado.")

    auditoria_id = datos_hallazgo["auditoria_id"]
    finalidad = _finalidad_evento(sesion.org_id, auditoria_id, datos_hallazgo["evento_id"])
    contexto = {
        "eventoId": datos_hallazgo["evento_id"],
        "idRN": datos_hallazgo["id_rn"],
        "finalidad": finalidad,
        "motivoCodigo": datos_hallazgo["motivo"],
    }
    acciones = catalogo_acciones()
    ejecucion_p3_id = uuid4()

    # Paso 1: Recuperación RAG (fuera de bloqueo de fila para no bloquear cierres concurrentes).
    try:
        fragmentos = recuperar_fragmentos(
            sesion.org_id,
            entrada.corpusVersion,
            id_rn=contexto["idRN"],
            finalidad=contexto["finalidad"],
            motivo_codigo=contexto["motivoCodigo"],
        )
    except ErrorAcceso:
        raise
    except Exception:
        with transaccion() as conexion:
            registrar_rag_resultado(
                conexion, sesion.org_id, auditoria_id, ejecucion_p3_id,
                corpus_version=entrada.corpusVersion, fragmento_ids=[],
                estado="ERROR", codigo_motivo="GENERACION_NO_DISPONIBLE",
            )
        raise ErrorAcceso(
            503,
            "GENERACION_NO_DISPONIBLE",
            "La recuperación de fragmentos no está disponible en este momento.",
        ) from None

    fragmento_ids = [f["fragmentoId"] for f in fragmentos]

    # Paso 2: Inferencia GenAI (fuera de bloqueo de fila).
    if fragmentos:
        try:
            salida_modelo = inferir_recomendacion(contexto, fragmentos, acciones)
        except (
            ErrorGeneracion, HTTPError, URLError, TimeoutError, OSError,
            HTTPException, ValueError, KeyError, TypeError, RuntimeError,
        ):
            with transaccion() as conexion:
                registrar_rag_resultado(
                    conexion, sesion.org_id, auditoria_id, ejecucion_p3_id,
                    corpus_version=entrada.corpusVersion, fragmento_ids=fragmento_ids,
                    estado="OK",
                )
                registrar_genai_resultado(
                    conexion, sesion.org_id, auditoria_id, ejecucion_p3_id,
                    estado="ERROR", codigo_motivo="GENERACION_NO_DISPONIBLE",
                )
            raise ErrorAcceso(
                503,
                "GENERACION_NO_DISPONIBLE",
                "El servicio de generación no está disponible en este momento.",
            ) from None
        estado_final, afirmaciones, motivo_codigo = _validar_salida(
            salida_modelo, fragmentos, contexto, acciones,
        )
        modelo_id = str(salida_modelo.get("modeloId") or "desconocido")
        modelo_version = str(salida_modelo.get("modeloVersion") or modelo_id)
    else:
        estado_final, afirmaciones, motivo_codigo = "ABSTENCION", [], SOPORTE_INSUFICIENTE
        modelo_id, modelo_version = "sin-invocacion", "sin-invocacion"

    fragmentos_publicos = [fragmento_publico(f) for f in fragmentos]

    # Paso 3: Revalidación transaccional del cierre, persistencia y trazas.
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        bloqueado = cursor.execute(
            "SELECT estado FROM hallazgos WHERE org_id = %s AND hallazgo_id = %s FOR UPDATE",
            (sesion.org_id, hallazgo_id),
        ).fetchone()
        if bloqueado is None:
            raise error_recurso()
        if bloqueado["estado"] == "CERRADO":
            raise ErrorAcceso(409, "HALLAZGO_CERRADO", "El hallazgo ya está cerrado.")

        fila = cursor.execute(
            """
            INSERT INTO recomendaciones_hallazgo (
                org_id, hallazgo_id, auditoria_id, ejecucion_p3_id, corpus_version,
                fragmentos_recuperados, modelo_id, modelo_version, estado,
                afirmaciones, motivo_codigo
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING ejecucion_p3_id AS "ejecucionP3Id", corpus_version AS "corpusVersion",
                      estado, afirmaciones, fragmentos_recuperados AS "fragmentosRecuperados",
                      modelo_id AS "modeloId", modelo_version AS "modeloVersion",
                      motivo_codigo AS "motivoCodigo"
            """,
            (
                sesion.org_id, hallazgo_id, auditoria_id, ejecucion_p3_id,
                entrada.corpusVersion, Jsonb(fragmentos_publicos), modelo_id, modelo_version,
                estado_final, Jsonb(afirmaciones), motivo_codigo,
            ),
        ).fetchone()

        referencia = Referencia("RECOMENDACION", ejecucion_p3_id)
        registrar_rag_resultado(
            conexion, sesion.org_id, auditoria_id, ejecucion_p3_id,
            corpus_version=entrada.corpusVersion, fragmento_ids=fragmento_ids,
            estado="OK" if fragmentos else "VACIO",
        )
        registrar_genai_resultado(
            conexion, sesion.org_id, auditoria_id, ejecucion_p3_id,
            estado=estado_final, modelo_id=modelo_id, modelo_version=modelo_version,
            codigo_motivo=motivo_codigo, referencia=referencia,
        )
        if estado_final == "ABSTENCION" and motivo_codigo == SOPORTE_INSUFICIENTE:
            registrar_abstencion_p3(
                conexion, sesion.org_id, auditoria_id, ejecucion_p3_id, referencia,
            )

    return _recomendacion_publica(fila)


def listar_recomendaciones(
    org_id: str,
    hallazgo_id: UUID,
    *,
    limite: int,
    desde: int,
) -> list[dict]:
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        existe = cursor.execute(
            "SELECT 1 FROM hallazgos WHERE org_id = %s AND hallazgo_id = %s",
            (org_id, hallazgo_id),
        ).fetchone()
        if existe is None:
            raise error_recurso()
        filas = cursor.execute(
            """
            SELECT ejecucion_p3_id AS "ejecucionP3Id", corpus_version AS "corpusVersion",
                   estado, afirmaciones, fragmentos_recuperados AS "fragmentosRecuperados",
                   modelo_id AS "modeloId", modelo_version AS "modeloVersion",
                   motivo_codigo AS "motivoCodigo"
            FROM recomendaciones_hallazgo
            WHERE org_id = %s AND hallazgo_id = %s
            ORDER BY secuencia ASC
            LIMIT %s OFFSET %s
            """,
            (org_id, hallazgo_id, limite, desde),
        ).fetchall()
    return [_recomendacion_publica(f) for f in filas]
