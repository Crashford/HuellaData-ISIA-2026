"""Reloj UTC y política configurable de retención del prototipo."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from os import environ


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def en_utc(instante: datetime) -> datetime:
    if instante.utcoffset() is None:
        raise ValueError("El instante requiere zona horaria.")
    return instante.astimezone(UTC)


class Categoria(StrEnum):
    EVIDENCIAS = "EVIDENCIAS"
    SNAPSHOTS = "SNAPSHOTS"
    LOGS = "LOGS"
    HISTORIAL = "HISTORIAL"


class PlazoPendiente(ValueError):
    """La categoría aún carece de un plazo aprobado y configurado."""


class Retencion:
    def __init__(self, plazos: Mapping[Categoria, timedelta], reloj: Callable[[], datetime]):
        self._plazos = dict(plazos)
        self._reloj = reloj

    @classmethod
    def desde_entorno(
        cls, entorno: Mapping[str, str] | None = None, *, reloj: Callable[[], datetime] = ahora_utc
    ) -> "Retencion":
        variables = environ if entorno is None else entorno
        plazos = {}
        for categoria in Categoria:
            nombre = f"HUELLADATA_RETENCION_{categoria.value}_DIAS"
            valor = variables.get(nombre, "").strip()
            if not valor:
                continue
            try:
                dias = int(valor)
                if dias <= 0:
                    raise ValueError
                plazos[categoria] = timedelta(days=dias)
            except (ValueError, OverflowError):
                raise ValueError(f"{nombre} requiere un número entero positivo de días.") from None
        return cls(plazos, reloj)

    def vencimiento(self, categoria: Categoria, desde: datetime) -> datetime:
        if categoria not in self._plazos:
            raise PlazoPendiente(f"Plazo pendiente para {categoria.value}.")
        return en_utc(desde) + self._plazos[categoria]

    def vencido(self, categoria: Categoria, desde: datetime) -> bool:
        return en_utc(self._reloj()) >= self.vencimiento(categoria, desde)
