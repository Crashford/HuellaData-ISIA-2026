"""Codificación estable para peticiones y snapshots del prototipo."""

from dataclasses import asdict, is_dataclass
from datetime import datetime
from hashlib import sha256
import json

from ..configuracion import en_utc


def _codificar(valor):
    if isinstance(valor, datetime):
        return en_utc(valor).isoformat()
    if isinstance(valor, (set, frozenset)):
        return sorted(valor)
    if is_dataclass(valor):
        return asdict(valor)
    raise TypeError("Valor no apto para la representación canónica.")


def canonico(valor) -> str:
    return json.dumps(
        valor, default=_codificar, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )


def huella(valor) -> str:
    return sha256(canonico(valor).encode("utf-8")).hexdigest()
