"""Tipos de los datos minimizados recibidos de las integraciones."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..configuracion import en_utc

MAX_PAGINAS = 10
MAX_CARACTERES_PAGINA = 20_000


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


class DocumentoReferencia(BaseModel):
    """Documento del historial cuyo contenido debe extraerse antes de evaluar (RF-02).

    El historial solo lleva la referencia. El texto se lee aparte con `leer_documento`
    para que no quede persistido en la cobertura ni en el snapshot.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    tipo: Literal["DOCUMENTO"]
    paginas: int = Field(ge=1, le=MAX_PAGINAS)
    evidencia: ReferenciaEvidencia


class DocumentoFuente(BaseModel):
    """Texto de un documento sintético, devuelto solo por `leer_documento`."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    documentoId: str
    paginas: tuple[str, ...] = Field(min_length=1, max_length=MAX_PAGINAS)
    evidencia: ReferenciaEvidencia

    @field_validator("paginas")
    @classmethod
    def _longitud(cls, paginas: tuple[str, ...]) -> tuple[str, ...]:
        if any(len(pagina) > MAX_CARACTERES_PAGINA for pagina in paginas):
            raise ValueError("Página demasiado extensa.")
        return paginas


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
