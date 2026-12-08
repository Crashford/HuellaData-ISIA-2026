"""Catálogo inmutable utilizado por el motor determinista de P1."""

from dataclasses import dataclass
from datetime import datetime

from ..configuracion import en_utc


@dataclass(frozen=True)
class Regla:
    id_rn: str
    version: str
    riesgo_si_inconsistencia: str | None = None


@dataclass(frozen=True)
class Excepcion:
    finalidades: frozenset[str]
    desde: datetime
    hasta: datetime
    justificacion: str
    evidencia_id: str | None = None
    aprobado_por: str | None = None
    aprobada_en: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "desde", en_utc(self.desde))
        object.__setattr__(self, "hasta", en_utc(self.hasta))
        object.__setattr__(self, "finalidades", frozenset(self.finalidades))
        if self.desde >= self.hasta:
            raise ValueError("La excepción requiere una vigencia positiva.")
        if self.aprobada_en is not None:
            object.__setattr__(self, "aprobada_en", en_utc(self.aprobada_en))

    def aplica(self, finalidad: str, instante: datetime) -> bool:
        return finalidad in self.finalidades and self.desde <= instante < self.hasta

    @property
    def verificada(self) -> bool:
        return bool(self.justificacion.strip() and self.evidencia_id and self.aprobado_por and self.aprobada_en)


@dataclass(frozen=True)
class Politica:
    org_id: str
    politica_id: str
    version: str
    desde: datetime
    hasta: datetime
    reglas: tuple[Regla, ...]
    precedencia_version: str
    excepciones: tuple[Excepcion, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "desde", en_utc(self.desde))
        object.__setattr__(self, "hasta", en_utc(self.hasta))
        object.__setattr__(self, "reglas", tuple(self.reglas))
        object.__setattr__(self, "excepciones", tuple(self.excepciones))
        if self.desde >= self.hasta:
            raise ValueError("La política requiere una vigencia positiva.")
        if len({regla.id_rn for regla in self.reglas}) != len(self.reglas):
            raise ValueError("Una versión de política admite una versión por regla.")

    def vigente(self, org_id: str, instante: datetime) -> bool:
        return self.org_id == org_id and self.desde <= instante < self.hasta


def catalogo_sintetico(org_id: str) -> tuple[Politica, ...]:
    return (
        Politica(
            org_id, "POL-SIM-01", "2",
            datetime.fromisoformat("2026-10-01T00:00:00Z"), datetime.fromisoformat("2026-12-01T00:00:00Z"),
            (Regla("RN-02", "2", riesgo_si_inconsistencia="MEDIO"),), "1",
        ),
    )
