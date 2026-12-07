"""Evaluación temporal de autorizaciones y revocaciones inmutables."""

from dataclasses import dataclass
from datetime import datetime

from ..configuracion import en_utc


@dataclass(frozen=True)
class VersionAutorizacion:
    autorizacion_id: str
    titular_id: str
    version: int
    finalidades: frozenset[str]
    desde: datetime | None
    hasta: datetime | None
    evidencia_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "finalidades", frozenset(self.finalidades))
        if self.desde is not None:
            object.__setattr__(self, "desde", en_utc(self.desde))
        if self.hasta is not None:
            object.__setattr__(self, "hasta", en_utc(self.hasta))
        if self.desde is not None and self.hasta is not None and self.hasta <= self.desde:
            raise ValueError("El intervalo de autorización debe ser positivo.")


@dataclass(frozen=True)
class Revocacion:
    autorizacion_id: str
    efectiva_desde: datetime
    finalidades: frozenset[str]
    evidencia_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "efectiva_desde", en_utc(self.efectiva_desde))
        object.__setattr__(self, "finalidades", frozenset(self.finalidades))


@dataclass(frozen=True)
class DecisionAutorizacion:
    aplicable: bool
    indeterminada: bool
    evidencia_ids: tuple[str, ...]


def resolver_autorizacion(
    titular_id: str,
    finalidad: str,
    instante: datetime,
    historial: tuple[VersionAutorizacion, ...],
    revocaciones: tuple[Revocacion, ...] = (),
) -> DecisionAutorizacion:
    momento = en_utc(instante)
    vigentes = {}
    evidencia = set()
    fecha_desconocida = False
    for version in historial:
        if version.titular_id != titular_id:
            continue
        evidencia.add(version.evidencia_id)
        if version.desde is None:
            if finalidad in version.finalidades and (version.hasta is None or momento < version.hasta):
                fecha_desconocida = True
            continue
        if version.desde <= momento:
            anterior = vigentes.get(version.autorizacion_id)
            if anterior is None or (version.desde, version.version) > (anterior.desde, anterior.version):
                vigentes[version.autorizacion_id] = version

    aplicable = False
    for version in vigentes.values():
        if finalidad not in version.finalidades or (version.hasta is not None and momento >= version.hasta):
            continue
        efectivas = [
            revocacion
            for revocacion in revocaciones
            if revocacion.autorizacion_id == version.autorizacion_id
            and finalidad in revocacion.finalidades
            and revocacion.efectiva_desde <= momento
        ]
        evidencia.update(revocacion.evidencia_id for revocacion in efectivas)
        if not efectivas:
            aplicable = True
    return DecisionAutorizacion(aplicable, fecha_desconocida and not aplicable, tuple(sorted(evidencia)))
