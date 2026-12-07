"""Correlación exacta de identificadores en una organización y fuente."""

from dataclasses import dataclass
from unicodedata import normalize


def normalizar_identificador(valor: str) -> str:
    return normalize("NFKC", valor).strip().casefold()


@dataclass(frozen=True)
class VinculoOrigen:
    org_id: str
    fuente_id: str
    id_externo: str
    titular_id: str

    @property
    def id_externo_normalizado(self) -> str:
        return normalizar_identificador(self.id_externo)


@dataclass(frozen=True)
class Identidad:
    titular_id: str | None
    motivo: str | None = None


def correlacionar(
    org_id: str, fuente_id: str, id_externo: str, vinculos: tuple[VinculoOrigen, ...]
) -> Identidad:
    clave = normalizar_identificador(id_externo)
    candidatos = {
        vinculo.titular_id
        for vinculo in vinculos
        if clave
        and (vinculo.org_id, vinculo.fuente_id) == (org_id, fuente_id)
        and vinculo.id_externo_normalizado == clave
    }
    if len(candidatos) == 1:
        return Identidad(next(iter(candidatos)))
    return Identidad(None, "IDENTIDAD_AMBIGUA" if candidatos else "IDENTIDAD_NO_CONFIRMADA")
