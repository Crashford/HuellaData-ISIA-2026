"""Servidor MCP stdio de solo lectura para fuentes locales sintéticas."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..configuracion import en_utc
from .modelo import DocumentoFuente, DocumentoReferencia, EventoFuente, RegistroDocumental

PROTOCOLO = "2025-11-25"


class PaginaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cursor: str | None = None
    limite: int = Field(strict=True, ge=1, le=100)


class ListarEventos(PaginaEntrada):
    desde: datetime
    hasta: datetime


class ConsultarHistorial(PaginaEntrada):
    identificadorFicticio: str = Field(min_length=1)
    hasta: datetime


class LeerDocumento(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documentoId: str = Field(min_length=1)


class PaginaEventos(BaseModel):
    items: list[EventoFuente]
    siguienteCursor: str | None = None


class PaginaHistorial(BaseModel):
    items: list[RegistroDocumental | DocumentoReferencia]
    siguienteCursor: str | None = None


CATALOGO = {
    "listar_eventos": (ListarEventos, PaginaEventos),
    "consultar_historial": (ConsultarHistorial, PaginaHistorial),
    "leer_documento": (LeerDocumento, DocumentoFuente),
}


class FuenteNoDisponible(Exception):
    pass


def minimizar(registro: dict) -> dict:
    return {
        **registro,
        "evidencia": {k: registro["evidencia"][k] for k in ("fuenteId", "idOrigenFicticio", "localizador", "hash")},
    }


def paginar(items: list[dict], filtro: dict, cursor: str | None, limite: int) -> dict:
    huella = sha256(json.dumps([filtro, items], sort_keys=True).encode()).hexdigest()
    inicio = 0
    if cursor is not None:
        pos, separador, firma = cursor.partition(".")
        if not separador or firma != huella or not pos.isascii() or not pos.isdecimal() or len(pos) > 9:
            raise ValueError("Cursor inválido.")
        inicio = int(pos)
        if not 0 < inicio < len(items):
            raise ValueError("Cursor fuera de rango.")
    fin = inicio + limite
    return {"items": items[inicio:fin], "siguienteCursor": f"{fin}.{huella}" if fin < len(items) else None}


class FuentesSinteticas:
    def __init__(self, ruta: Path, org_id: str):
        self.datos = json.loads(ruta.read_text(encoding="utf-8"))
        if not org_id or self.datos["organizacionId"] != org_id:
            raise ValueError("Fuente fuera del contexto de organización.")
        self.org_id = org_id

    def consultar(self, herramienta: str, parametros: BaseModel) -> dict:
        if isinstance(parametros, LeerDocumento):
            return self.leer_documento(parametros.documentoId)
        if isinstance(parametros, ListarEventos):
            desde, hasta = en_utc(parametros.desde), en_utc(parametros.hasta)
            if desde >= hasta:
                raise ValueError("Intervalo inválido.")
            items = [
                minimizar(item)
                for item in self.datos["eventos"]
                if desde <= en_utc(datetime.fromisoformat(item["instante"])) < hasta
            ]
            items.sort(key=lambda item: (en_utc(datetime.fromisoformat(item["instante"])), item["eventoId"]))
        else:
            titular = parametros.identificadorFicticio
            hasta = en_utc(parametros.hasta)
            if titular in self.datos["fallosDocumentales"]:
                raise FuenteNoDisponible()
            items = []
            for item in self.datos["historial"].get(titular, []):
                inicio = item.get("efectivaDesde") or item.get("desde")
                if inicio is None or en_utc(datetime.fromisoformat(inicio)) <= hasta:
                    items.append(minimizar(item))
        filtro = {"orgId": self.org_id, "herramienta": herramienta, **parametros.model_dump(mode="json", exclude={"cursor", "limite"})}
        return paginar(items, filtro, parametros.cursor, parametros.limite)


    def leer_documento(self, documento_id: str) -> dict:
        referencia = next((
            item for registros in self.datos["historial"].values() for item in registros
            if item.get("tipo") == "DOCUMENTO" and item["id"] == documento_id
        ), None)
        contenido = self.datos.get("documentos", {}).get(documento_id)
        if referencia is None or contenido is None:
            raise ValueError("Documento inexistente.")
        if len(contenido["paginas"]) != referencia["paginas"]:
            raise ValueError("El documento no coincide con su referencia.")
        return {"documentoId": documento_id, "paginas": contenido["paginas"],
                "evidencia": minimizar(referencia)["evidencia"]}


def error(codigo: int, mensaje: str) -> dict:
    return {"error": {"code": codigo, "message": mensaje}}


def responder(metodo: str, params: dict, fuentes: FuentesSinteticas) -> dict:
    if metodo == "tools/list":
        return {"result": {"tools": [
            {
                "name": nombre,
                "inputSchema": entrada.model_json_schema(),
                "outputSchema": salida.model_json_schema(),
                "annotations": {"readOnlyHint": True},
            }
            for nombre, (entrada, salida) in CATALOGO.items()
        ]}}
    if metodo != "tools/call":
        return error(-32601, "Método no disponible.")
    herramienta = params.get("name")
    if not isinstance(herramienta, str) or herramienta not in CATALOGO:
        return error(-32602, "OPERACION_DENEGADA")
    entrada, salida = CATALOGO[herramienta]
    try:
        argumentos = entrada.model_validate(params.get("arguments", {}))
        pagina = salida.model_validate(fuentes.consultar(herramienta, argumentos)).model_dump(mode="json", exclude_none=True)
    except FuenteNoDisponible:
        return {"result": {"isError": True, "content": [{"type": "text", "text": "FUENTE_NO_DISPONIBLE"}]}}
    except (ValidationError, ValueError):
        return {"result": {"isError": True, "content": [{"type": "text", "text": "CONSULTA_INVALIDA"}]}}
    return {"result": {"structuredContent": pagina, "content": [{"type": "text", "text": json.dumps(pagina)}]}}


def servir(fuentes: FuentesSinteticas) -> None:
    negociado = False
    listo = False
    for linea in sys.stdin:
        identificador = None
        try:
            mensaje = json.loads(linea)
        except json.JSONDecodeError:
            resultado = error(-32700, "JSON inválido.")
        else:
            if not isinstance(mensaje, dict) or mensaje.get("jsonrpc") != "2.0":
                resultado = error(-32600, "Solicitud inválida.")
            else:
                identificador = mensaje.get("id")
                metodo = mensaje.get("method")
                if "id" not in mensaje:
                    if metodo == "notifications/initialized" and negociado:
                        listo = True
                    continue
                params = mensaje.get("params", {})
                if not isinstance(params, dict) or not isinstance(metodo, str):
                    resultado = error(-32602, "Parámetros inválidos.")
                elif metodo == "initialize" and not negociado:
                    negociado = True
                    resultado = {"result": {
                        "protocolVersion": PROTOCOLO,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "huelladata-fuentes", "version": "0.1.0"},
                    }}
                elif not listo:
                    resultado = error(-32002, "La sesión MCP no está inicializada.")
                else:
                    resultado = responder(metodo, params, fuentes)
        print(json.dumps({"jsonrpc": "2.0", "id": identificador, **resultado}), flush=True)


def main() -> int:
    try:
        fuentes = FuentesSinteticas(
            Path(os.environ["HUELLADATA_FUENTES_SINTETICAS"]), os.environ["HUELLADATA_MCP_ORG_ID"]
        )
    except (OSError, ValueError, KeyError, TypeError):
        print("Configuración inválida de fuentes sintéticas.", file=sys.stderr)
        return 2
    servir(fuentes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
