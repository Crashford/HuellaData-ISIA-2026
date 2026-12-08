"""Compara una ejecución del motor con el resultado original de P1."""

from uuid import uuid4

from psycopg.types.json import Jsonb

from ..persistencia import transaccion
from ..seguridad import ErrorAcceso, Sesion
from .evaluacion_snapshot import VersionNoDisponible, evaluar_snapshot
from .paquete import cargar_paquete, comprobar_paquete
from .registro import registrar_motor_reproducido
from .snapshot import listar_evaluaciones


def _resultado(estado: str, evidencias, coberturas) -> dict:
    return {"estado": estado, "evidenciaIds": sorted(set(evidencias)), "coberturaIds": sorted(set(coberturas))}


def reproducir(auditor: Sesion, auditoria_id: str, enviado: dict) -> dict:
    auditoria, retenido = cargar_paquete(auditor, auditoria_id)
    comprobar_paquete(enviado, retenido)
    documento = retenido.snapshot
    try:
        if (documento.get("motorVersion"), documento.get("politicas")) != (
            auditoria["motor_version"], auditoria["politicas"],
        ):
            raise VersionNoDisponible("Las versiones fijadas no están disponibles en el snapshot.")
        evaluaciones, _ = evaluar_snapshot(documento)
    except VersionNoDisponible as error:
        raise ErrorAcceso(409, "VERSION_NO_DISPONIBLE", str(error)) from None

    original = {
        (fila["evento_id"], fila["id_rn"]): _resultado(fila["estado"], fila["evidencia_ids"], fila["cobertura_ids"])
        for fila in listar_evaluaciones(auditor.org_id, auditoria_id)
    }
    repetida = {
        (fila.evento_id, fila.id_rn): _resultado(fila.estado, fila.evidencia_ids, fila.cobertura_ids)
        for fila in evaluaciones
    }
    respuesta = {
        "coincide": original == repetida,
        "comparaciones": [
            {"eventoId": evento, "idRN": regla, "original": original.get((evento, regla)),
             "reproducido": repetida.get((evento, regla))}
            for evento, regla in sorted(original.keys() | repetida.keys())
        ],
    }
    ejecucion_id = uuid4()
    alcance = (auditor.org_id, auditoria_id)
    with transaccion() as conexion:
        conexion.execute(
            "SELECT 1 FROM auditorias WHERE org_id = %s AND auditoria_id = %s FOR UPDATE",
            alcance,
        )
        conexion.execute(
            """
            INSERT INTO reproducciones_auditoria (org_id, auditoria_id, reproduccion_id, comparacion)
            VALUES (%s, %s, %s, %s)
            """,
            (*alcance, ejecucion_id, Jsonb(respuesta)),
        )
        registrar_motor_reproducido(conexion, *alcance, ejecucion_id, documento["motorVersion"])
    return respuesta
