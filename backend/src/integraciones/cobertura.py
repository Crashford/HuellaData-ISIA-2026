"""Avance durable de lecturas MCP con cobertura por ámbito."""

from dataclasses import dataclass
from datetime import datetime
import json
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from psycopg.types.json import Jsonb

from ..configuracion import en_utc
from ..persistencia import transaccion
from .cliente_mcp import ClienteMcp, ErrorMcp


@dataclass(frozen=True)
class AmbitoLectura:
    org_id: str
    auditoria_id: str
    fuente_id: Literal["crm", "documental"]
    ambito: str
    desde: datetime
    hasta: datetime

    def __post_init__(self) -> None:
        if self.fuente_id not in {"crm", "documental"}:
            raise ValueError("La fuente no está habilitada para este prototipo.")
        object.__setattr__(self, "desde", en_utc(self.desde))
        object.__setattr__(self, "hasta", en_utc(self.hasta))
        if self.desde >= self.hasta:
            raise ValueError("La cobertura requiere un intervalo positivo.")

    @property
    def cobertura_id(self):
        clave = [self.org_id, self.auditoria_id, self.fuente_id, self.ambito, self.desde.isoformat(), self.hasta.isoformat()]
        return uuid5(NAMESPACE_URL, json.dumps(clave))


@dataclass(frozen=True)
class Cobertura:
    lectura: AmbitoLectura
    estado: str
    cursor_confirmado: str | None = None
    intentos: int = 0
    error_codigo: str | None = None
    items: tuple[dict, ...] = ()
    evidencia_expira_en: datetime | None = None
    fallos_consecutivos: int = 0

    @property
    def cobertura_id(self) -> str:
        return str(self.lectura.cobertura_id)

    @property
    def intervalos_leidos(self) -> tuple[tuple[datetime, datetime], ...]:
        if self.estado == "COMPLETA":
            return ((self.lectura.desde, self.lectura.hasta),)
        return ()


def cargar_cobertura(lectura: AmbitoLectura) -> Cobertura | None:
    with transaccion() as conexion:
        fila = conexion.execute(
            """
            SELECT estado, cursor_confirmado, intentos, error_codigo, items, evidencia_expira_en, fallos_consecutivos
            FROM coberturas WHERE org_id = %s AND cobertura_id = %s
            """,
            (lectura.org_id, lectura.cobertura_id),
        ).fetchone()
    return _desde_fila(lectura, fila) if fila else None


def _desde_fila(lectura: AmbitoLectura, fila: tuple) -> Cobertura:
    estado, cursor, intentos, error, items, expira_en, fallos = fila
    return Cobertura(lectura, estado, cursor, intentos, error, tuple(items), expira_en, fallos)


def guardar_avance(
    lectura: AmbitoLectura, cursor_leido: str | None, *,
    items: tuple[dict, ...] = (), siguiente: str | None = None, error: str | None = None,
    evidencia_expira_en: datetime | None = None, verificar_vigencia=None,
) -> Cobertura:
    """Confirma página y cursor juntos. Conserva el avance al fallar una lectura."""
    if error is None and siguiente is not None and siguiente == cursor_leido:
        raise ValueError("El cursor no avanzó.")
    clave = (lectura.org_id, lectura.cobertura_id)
    with transaccion() as conexion:
        if verificar_vigencia is not None:
            verificar_vigencia(conexion)
        conexion.execute(
            """
            INSERT INTO coberturas (org_id, cobertura_id, auditoria_id, fuente_id, ambito, desde, hasta,
                                    estado, evidencia_expira_en)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'NO_DISPONIBLE', %s) ON CONFLICT DO NOTHING
            """,
            (*clave, lectura.auditoria_id, lectura.fuente_id, lectura.ambito, lectura.desde,
             lectura.hasta, evidencia_expira_en),
        )
        anterior = _desde_fila(lectura, conexion.execute(
            """
            SELECT estado, cursor_confirmado, intentos, error_codigo, items, evidencia_expira_en, fallos_consecutivos
            FROM coberturas WHERE org_id = %s AND cobertura_id = %s FOR UPDATE
            """,
            clave,
        ).fetchone())
        if anterior.estado == "COMPLETA" or anterior.cursor_confirmado != cursor_leido:
            return anterior
        if error is None:
            acumulados = anterior.items + items
            estado = "PARCIAL" if siguiente is not None else "COMPLETA"
            cursor = siguiente
        else:
            acumulados = anterior.items
            estado = "PARCIAL" if anterior.cursor_confirmado is not None else "NO_DISPONIBLE"
            cursor = anterior.cursor_confirmado
        fila = conexion.execute(
            """
            UPDATE coberturas SET estado = %s, cursor_confirmado = %s, intentos = intentos + 1,
                error_codigo = %s, items = %s, fallos_consecutivos = %s WHERE org_id = %s AND cobertura_id = %s
            RETURNING estado, cursor_confirmado, intentos, error_codigo, items, evidencia_expira_en, fallos_consecutivos
            """,
            (estado, cursor, error, Jsonb(list(acumulados)),
             anterior.fallos_consecutivos + 1 if error is not None else 0, *clave),
        ).fetchone()
        return _desde_fila(lectura, fila)


def capturar_cobertura(
    cliente: ClienteMcp, lectura: AmbitoLectura, *, limite: int = 100,
    evidencia_expira_en: datetime | None = None, verificar_vigencia=None,
) -> Cobertura:
    if cliente.org_id != lectura.org_id:
        raise ValueError("La sesión MCP y el ámbito de cobertura deben pertenecer a la misma organización.")
    actual = cargar_cobertura(lectura)
    while actual is None or actual.estado != "COMPLETA":
        cursor = actual.cursor_confirmado if actual else None
        try:
            if lectura.fuente_id == "crm":
                pagina = cliente.listar_eventos(lectura.desde, lectura.hasta, cursor=cursor, limite=limite)
            else:
                pagina = cliente.consultar_historial(lectura.ambito, lectura.hasta, cursor=cursor, limite=limite)
            if pagina.siguienteCursor is not None and pagina.siguienteCursor == cursor:
                raise ErrorMcp("CURSOR_NO_AVANZA")
        except ErrorMcp as exc:
            return guardar_avance(
                lectura, cursor, error=exc.codigo, evidencia_expira_en=evidencia_expira_en,
                verificar_vigencia=verificar_vigencia
            )
        actual = guardar_avance(
            lectura, cursor, items=tuple(item.model_dump(mode="json", exclude_none=True) for item in pagina.items),
            siguiente=pagina.siguienteCursor, evidencia_expira_en=evidencia_expira_en,
            verificar_vigencia=verificar_vigencia,
        )
    return actual
