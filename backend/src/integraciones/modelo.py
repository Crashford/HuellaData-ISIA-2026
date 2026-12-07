"""Tipos de los datos minimizados recibidos de las integraciones."""

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from ..configuracion import en_utc


class ReferenciaEvidencia(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    fuenteId: str
    idOrigenFicticio: str
    localizador: str
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @property
    def evidencia_id(self) -> str:
        return self.idOrigenFicticio


class EventoFuente(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    eventoId: str
    identificadorFicticio: str
    instante: datetime
    finalidad: str
    evidencia: ReferenciaEvidencia


class RegistroDocumental(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    tipo: str
    finalidades: tuple[str, ...]
    desde: datetime | None = None
    hasta: datetime | None = None
    efectivaDesde: datetime | None = None
    evidencia: ReferenciaEvidencia


@dataclass(frozen=True)
class EventoTratamiento:
    org_id: str
    fuente_id: str
    evento_id: str
    identificador_ficticio: str
    instante: datetime
    finalidad: str
    evidencia_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "instante", en_utc(self.instante))

    @classmethod
    def desde_fuente(cls, org_id: str, evento: EventoFuente) -> "EventoTratamiento":
        return cls(
            org_id, evento.evidencia.fuenteId, evento.eventoId, evento.identificadorFicticio,
            evento.instante, evento.finalidad, evento.evidencia.evidencia_id,
        )
