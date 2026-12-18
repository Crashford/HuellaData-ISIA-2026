"""Evaluación determinista de entradas selladas para P1 y P2."""

from datetime import datetime

from ..autorizaciones.historial import DecisionAutorizacion, Revocacion, VersionAutorizacion, resolver_autorizacion
from ..cumplimiento.politicas import Excepcion, Politica, Regla
from ..identidad.modelo import VinculoOrigen, correlacionar
from ..integraciones.cobertura import AmbitoLectura, Cobertura
from ..integraciones.modelo import EventoFuente, EventoTratamiento, RegistroDocumental
from .motor import VERSION_MOTOR, Evaluacion, evaluar

VERSIONES_REGLAS = {"RN-02": {"1", "2"}}
VERSIONES_PRECEDENCIA = {"1"}


class VersionNoDisponible(RuntimeError):
    pass


def _cobertura(documento: dict) -> Cobertura:
    datos = documento["lectura"]
    ambito = AmbitoLectura(
        datos["org_id"], datos["auditoria_id"], datos["fuente_id"], datos["ambito"],
        datetime.fromisoformat(datos["desde"]), datetime.fromisoformat(datos["hasta"]),
    )
    expira = documento["evidencia_expira_en"]
    return Cobertura(
        ambito, documento["estado"], documento["cursor_confirmado"], documento["intentos"],
        documento["error_codigo"], tuple(documento["items"]),
        datetime.fromisoformat(expira) if expira else None, documento["fallos_consecutivos"],
    )


def _politica(documento: dict) -> Politica:
    excepciones = tuple(
        Excepcion(
            frozenset(e["finalidades"]), datetime.fromisoformat(e["desde"]), datetime.fromisoformat(e["hasta"]),
            e["justificacion"], e["evidencia_id"], e["aprobado_por"],
            datetime.fromisoformat(e["aprobada_en"]) if e["aprobada_en"] else None,
        )
        for e in documento["excepciones"]
    )
    return Politica(
        documento["org_id"], documento["politica_id"], documento["version"],
        datetime.fromisoformat(documento["desde"]), datetime.fromisoformat(documento["hasta"]),
        tuple(Regla(**r) for r in documento["reglas"]), documento["precedencia_version"], excepciones,
    )


def _registro(item: dict, extracciones: dict[str, dict]) -> RegistroDocumental | None:
    """Registro estructurado, o el extraído y sellado para un documento (RF-02).

    None indica un documento sin extracción utilizable: abstención, error o ausencia.
    """
    if item.get("tipo") != "DOCUMENTO":
        return RegistroDocumental.model_validate(item)
    extraccion = extracciones.get(item["id"])
    if extraccion is None or extraccion.get("estado") != "EXTRAIDA":
        return None
    return RegistroDocumental.model_validate(extraccion["registro"])


def _autorizacion(evento: EventoTratamiento, titular: str | None, documentos: tuple[Cobertura, ...],
                  extracciones: dict[str, dict]):
    if titular is None:
        return DecisionAutorizacion(False, True, ())
    versiones, revocaciones = [], []
    for cobertura in documentos:
        if cobertura.lectura.fuente_id != "documental" or cobertura.lectura.ambito != evento.identificador_ficticio:
            continue
        for item in cobertura.items:
            r = _registro(item, extracciones)
            if r is None:
                return DecisionAutorizacion(False, True, (item["evidencia"]["idOrigenFicticio"],))
            if r.tipo == "AUTORIZACION":
                versiones.append(VersionAutorizacion(
                    r.id, titular, 1, frozenset(r.finalidades), r.desde, r.hasta, r.evidencia.evidencia_id,
                ))
            elif r.tipo == "REVOCACION" and r.efectivaDesde is not None:
                revocaciones.append(Revocacion(r.id, r.efectivaDesde, frozenset(r.finalidades), r.evidencia.evidencia_id))
            else:
                return DecisionAutorizacion(False, True, (r.evidencia.evidencia_id,))
    return resolver_autorizacion(titular, evento.finalidad, evento.instante, tuple(versiones), tuple(revocaciones))


def evaluar_snapshot(documento: dict) -> tuple[list[Evaluacion], bool]:
    if documento.get("motorVersion") != VERSION_MOTOR:
        raise VersionNoDisponible("La versión del motor no está disponible.")
    for politica in documento["politicas"]:
        if not politica.get("version"):
            raise VersionNoDisponible("La versión de política no está disponible.")
        if politica.get("precedencia_version") not in VERSIONES_PRECEDENCIA:
            raise VersionNoDisponible("La versión de precedencia no está disponible.")
        for regla in politica["reglas"]:
            if regla.get("version") not in VERSIONES_REGLAS.get(regla.get("id_rn"), ()):
                raise VersionNoDisponible("La versión de la regla no está disponible.")
    org_id = documento["orgId"]
    politicas = tuple(_politica(p) for p in documento["politicas"])
    coberturas = tuple(_cobertura(c) for c in documento["coberturas"])
    vinculos = tuple(VinculoOrigen(**v) for v in documento["vinculos"])
    extracciones = {e["documentoId"]: e for e in documento.get("extracciones", ())}
    resultados = []
    for item in documento["eventos"]:
        evento = EventoTratamiento.desde_fuente(org_id, EventoFuente.model_validate(item))
        identidad = correlacionar(org_id, evento.fuente_id, evento.identificador_ficticio, vinculos)
        autorizacion = _autorizacion(evento, identidad.titular_id, coberturas, extracciones)
        reglas = sorted({r.id_rn for politica in politicas for r in politica.reglas}) or ["RN-02"]
        resultados.extend(
            evaluar(documento["auditoriaId"], evento, identidad, autorizacion, coberturas, politicas, id_rn=regla)
            for regla in reglas
        )
    parcial = (
        set(documento["fuentes"]) != {"crm", "documental"}
        or any(c.estado != "COMPLETA" for c in coberturas)
        or any(e["estado"] == "ERROR" for e in extracciones.values())
    )
    return resultados, parcial
