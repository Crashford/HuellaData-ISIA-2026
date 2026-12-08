"""Evalúa un evento y una regla sin acceder a fuentes ni persistencia."""

from dataclasses import dataclass
from enum import StrEnum

from ..autorizaciones.historial import DecisionAutorizacion
from ..cumplimiento.politicas import Politica, Regla
from ..identidad.modelo import Identidad
from ..integraciones.cobertura import Cobertura
from ..integraciones.modelo import EventoTratamiento

VERSION_MOTOR = "1"


class Estado(StrEnum):
    SIN_HALLAZGO = "SIN_HALLAZGO"
    POSIBLE_INCONSISTENCIA = "POSIBLE_INCONSISTENCIA"
    INDETERMINADO = "INDETERMINADO"
    EXCEPCION_VERIFICADA = "EXCEPCION_VERIFICADA"


@dataclass(frozen=True)
class ResultadoPolitica:
    politica_id: str
    politica_version: str
    regla_version: str
    precedencia_version: str
    estado: Estado
    motivo: str
    evidencia_ids: tuple[str, ...]


@dataclass(frozen=True)
class Evaluacion:
    evento_id: str
    id_rn: str
    version_regla: str | None
    estado: Estado
    motivo: str
    evidencia_ids: tuple[str, ...]
    cobertura_ids: tuple[str, ...]
    conflicto: tuple[ResultadoPolitica, ...] = ()
    riesgo_preliminar: str | None = None


def _resolver_politica(
    politica: Politica, regla: Regla, evento: EventoTratamiento,
    autorizacion: DecisionAutorizacion, evidencia: set[str],
) -> ResultadoPolitica:
    excepciones = [e for e in politica.excepciones if e.aplica(evento.finalidad, evento.instante)]
    verificadas = [e for e in excepciones if e.verificada]
    referencias = evidencia | {e.evidencia_id for e in excepciones if e.evidencia_id}
    if verificadas:
        estado, motivo = Estado.EXCEPCION_VERIFICADA, "EXCEPCION_APROBADA"
    elif excepciones:
        estado, motivo = Estado.INDETERMINADO, "EXCEPCION_PENDIENTE"
    elif autorizacion.aplicable:
        estado, motivo = Estado.SIN_HALLAZGO, "AUTORIZACION_APLICABLE"
    else:
        estado, motivo = Estado.POSIBLE_INCONSISTENCIA, "AUTORIZACION_NO_APLICABLE"
    return ResultadoPolitica(
        politica.politica_id, politica.version, regla.version, politica.precedencia_version,
        estado, motivo, tuple(sorted(referencias)),
    )


def evaluar(
    auditoria_id: str, evento: EventoTratamiento, identidad: Identidad,
    autorizacion: DecisionAutorizacion, coberturas: tuple[Cobertura, ...],
    politicas: tuple[Politica, ...], *, id_rn: str = "RN-02",
) -> Evaluacion:
    elegibles = sorted(
        (
            (politica, regla)
            for politica in politicas if politica.vigente(evento.org_id, evento.instante)
            for regla in politica.reglas if regla.id_rn == id_rn
        ),
        key=lambda par: (par[0].politica_id, par[0].version),
    )
    versiones = {regla.version for _, regla in elegibles}
    version = next(iter(versiones)) if len(versiones) == 1 else None
    usadas = [
        cobertura for cobertura in coberturas
        if cobertura.lectura.org_id == evento.org_id
        and cobertura.lectura.auditoria_id == auditoria_id
        and cobertura.lectura.desde <= evento.instante < cobertura.lectura.hasta
        and (
            cobertura.lectura.fuente_id == evento.fuente_id
            or (cobertura.lectura.fuente_id == "documental"
                and cobertura.lectura.ambito == evento.identificador_ficticio)
        )
    ]
    ids = tuple(sorted({c.cobertura_id for c in usadas}))
    fuentes = {c.lectura.fuente_id for c in usadas}
    evidencia = {evento.evidencia_id} if evento.evidencia_id else set()
    if identidad.titular_id is not None:
        evidencia.update(autorizacion.evidencia_ids)

    def indeterminado(motivo: str) -> Evaluacion:
        return Evaluacion(evento.evento_id, id_rn, version, Estado.INDETERMINADO, motivo, tuple(sorted(evidencia)), ids)

    if identidad.titular_id is None:
        return indeterminado(identidad.motivo or "IDENTIDAD_NO_CONFIRMADA")
    if not {evento.fuente_id, "documental"}.issubset(fuentes) or any(c.estado != "COMPLETA" for c in usadas):
        return indeterminado("COBERTURA_INCOMPLETA")
    if not evento.finalidad or not evento.evidencia_id or autorizacion.indeterminada:
        return indeterminado("EVIDENCIA_INSUFICIENTE")
    if not elegibles:
        return indeterminado("POLITICA_NO_DISPONIBLE")

    resultados = tuple(
        _resolver_politica(politica, regla, evento, autorizacion, evidencia)
        for politica, regla in elegibles
    )
    referencias = tuple(sorted({e for item in resultados for e in item.evidencia_ids}))
    if len({item.estado for item in resultados}) > 1:
        return Evaluacion(
            evento.evento_id, id_rn, version, Estado.INDETERMINADO,
            "CONFLICTO_POLITICAS_F06", referencias, ids, resultados,
        )
    estado, motivo = resultados[0].estado, resultados[0].motivo
    riesgos = {regla.riesgo_si_inconsistencia for _, regla in elegibles}
    riesgo = next(iter(riesgos)) if estado == Estado.POSIBLE_INCONSISTENCIA and len(riesgos) == 1 else None
    return Evaluacion(evento.evento_id, id_rn, version, estado, motivo, referencias, ids, riesgo_preliminar=riesgo)
