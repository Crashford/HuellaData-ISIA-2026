"""Sesiones del servidor y autorización por rol y organización."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated, TypeVar
from uuid import uuid4

import psycopg
from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .configuracion import ahora_utc, en_utc
from .persistencia import transaccion

T = TypeVar("T")
esquema_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Sesion:
    actor_id: str
    org_id: str
    rol: str


class ErrorAcceso(Exception):
    def __init__(self, estado: int, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.estado = estado
        self.codigo = codigo
        self.mensaje = mensaje


async def responder_error_acceso(_peticion: Request, error: ErrorAcceso) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.estado == 401 else None
    return JSONResponse(
        status_code=error.estado,
        content={"codigo": error.codigo, "mensaje": error.mensaje, "correlacionId": uuid4().hex},
        headers=headers,
    )


def crear_sesion(contexto: Sesion, expira_en: datetime) -> str:
    """Provisiona una sesión desde código servidor de confianza."""
    token = token_urlsafe(32)
    with transaccion() as conexion:
        conexion.execute(
            """
            INSERT INTO sesiones (token_digest, actor_id, org_id, rol, expira_en)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (sha256(token.encode()).digest(), contexto.actor_id, contexto.org_id, contexto.rol, en_utc(expira_en)),
        )
    return token


def obtener_sesion(
    credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(esquema_bearer)],
) -> Sesion:
    if credencial is None:
        raise ErrorAcceso(401, "SESION_REQUERIDA", "Se requiere una sesión válida.")
    digest = sha256(credencial.credentials.encode()).digest()
    try:
        with transaccion() as conexion:
            fila = conexion.execute(
                """
                SELECT actor_id, org_id, rol FROM sesiones
                WHERE token_digest = %s AND expira_en > %s AND revocada_en IS NULL
                """,
                (digest, ahora_utc()),
            ).fetchone()
    except psycopg.Error:
        raise ErrorAcceso(503, "SESIONES_NO_DISPONIBLES", "Servicio de sesiones no disponible.") from None
    if fila is None:
        raise ErrorAcceso(401, "SESION_REQUERIDA", "Se requiere una sesión válida.")
    return Sesion(*fila)


def requerir_auditor(sesion: Annotated[Sesion, Depends(obtener_sesion)]) -> Sesion:
    if sesion.rol != "AUDITOR":
        raise ErrorAcceso(403, "ROL_INSUFICIENTE", "Se requiere el rol de auditor.")
    return sesion


Auditor = Annotated[Sesion, Depends(requerir_auditor)]


def error_recurso() -> ErrorAcceso:
    return ErrorAcceso(404, "RECURSO_NO_ENCONTRADO", "Recurso no encontrado.")


def recurso_en_organizacion(
    sesion: Sesion, recurso_id: str, buscar: Callable[[str, str], T | None]
) -> T:
    recurso = buscar(sesion.org_id, recurso_id)
    if recurso is None:
        raise error_recurso()
    return recurso
