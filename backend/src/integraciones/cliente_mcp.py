"""Cliente para las herramientas de lectura de un servidor MCP local."""

from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
from uuid import uuid4

from pydantic import ValidationError

from ..configuracion import en_utc
from .modelo import DocumentoFuente
from .servidor_mcp import CATALOGO, PROTOCOLO, PaginaEventos, PaginaHistorial

HERRAMIENTAS = frozenset(CATALOGO)


class ErrorMcp(RuntimeError):
    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.codigo = codigo


class ClienteMcp:
    def __init__(self, proceso: subprocess.Popen, org_id: str, timeout: float, observador=None):
        self._proceso = proceso
        self._org_id = org_id
        self._observador = observador
        self._sesion_id = uuid4()
        self._timeout = timeout
        self._id = 0
        self._respuestas: Queue[str | None] = Queue()
        self._lector = Thread(target=self._recibir, daemon=True)
        self._lector.start()

    @property
    def org_id(self) -> str:
        return self._org_id

    def _recibir(self) -> None:
        try:
            for linea in self._proceso.stdout:
                self._respuestas.put(linea)
        finally:
            self._respuestas.put(None)

    def _enviar(self, metodo: str, params: dict, *, notificacion: bool = False) -> None:
        mensaje = {"jsonrpc": "2.0", "method": metodo, "params": params}
        if not notificacion:
            self._id += 1
            mensaje["id"] = self._id
        try:
            self._proceso.stdin.write(json.dumps(mensaje) + "\n")
            self._proceso.stdin.flush()
        except OSError:
            raise ErrorMcp("CONEXION_MCP_CERRADA") from None

    def _solicitar(self, metodo: str, params: dict) -> dict:
        estado = "OK"
        try:
            return self._intercambiar(metodo, params)
        except ErrorMcp as error:
            estado = {"TIMEOUT": "TIMEOUT", "OPERACION_DENEGADA": "DENEGADO"}.get(error.codigo, "ERROR")
            raise
        finally:
            if self._observador is not None:
                herramienta = params.get("name")
                self._observador(estado, {
                    "metodo": metodo, "sesionId": self._sesion_id, "solicitudId": self._id,
                    "herramienta": herramienta if herramienta in HERRAMIENTAS else None,
                    "versionProtocolo": PROTOCOLO,
                })

    def _intercambiar(self, metodo: str, params: dict) -> dict:
        self._enviar(metodo, params)
        try:
            linea = self._respuestas.get(timeout=self._timeout)
        except Empty:
            raise ErrorMcp("TIMEOUT") from None
        if linea is None:
            raise ErrorMcp("CONEXION_MCP_CERRADA")
        try:
            respuesta = json.loads(linea)
        except ValueError:
            raise ErrorMcp("RESPUESTA_MCP_INVALIDA") from None
        if not isinstance(respuesta, dict) or respuesta.get("id") != self._id or respuesta.get("jsonrpc") != "2.0":
            raise ErrorMcp("RESPUESTA_MCP_INVALIDA")
        if "error" in respuesta:
            codigo = respuesta["error"].get("message") if isinstance(respuesta["error"], dict) else None
            raise ErrorMcp("OPERACION_DENEGADA" if codigo == "OPERACION_DENEGADA" else "ERROR_MCP")
        resultado = respuesta.get("result")
        if not isinstance(resultado, dict):
            raise ErrorMcp("RESPUESTA_MCP_INVALIDA")
        if resultado.get("isError"):
            contenido = resultado.get("content")
            if not isinstance(contenido, list):
                raise ErrorMcp("RESPUESTA_MCP_INVALIDA")
            fuente_caida = any(
                isinstance(item, dict) and item.get("text") == "FUENTE_NO_DISPONIBLE" for item in contenido
            )
            raise ErrorMcp("FUENTE_NO_DISPONIBLE" if fuente_caida else "CONSULTA_INVALIDA")
        return resultado

    def inicializar(self) -> None:
        resultado = self._solicitar("initialize", {
            "protocolVersion": PROTOCOLO, "capabilities": {},
            "clientInfo": {"name": "huelladata-worker", "version": "0.1.0"},
        })
        capacidades = resultado.get("capabilities")
        if resultado.get("protocolVersion") != PROTOCOLO or not isinstance(capacidades, dict) or "tools" not in capacidades:
            raise ErrorMcp("PROTOCOLO_MCP_INCOMPATIBLE")
        self._enviar("notifications/initialized", {}, notificacion=True)

    def listar_herramientas(self) -> tuple[str, ...]:
        herramientas = self._solicitar("tools/list", {}).get("tools")
        if not isinstance(herramientas, list) or any(
            not isinstance(h, dict) or not isinstance(h.get("name"), str) for h in herramientas
        ):
            raise ErrorMcp("RESPUESTA_MCP_INVALIDA")
        return tuple(h["name"] for h in herramientas)

    def _llamar(self, nombre, argumentos, esquema):
        resultado = self._solicitar("tools/call", {"name": nombre, "arguments": argumentos})
        try:
            return esquema.model_validate(resultado.get("structuredContent"))
        except ValidationError:
            raise ErrorMcp("RESPUESTA_MCP_INVALIDA") from None

    def listar_eventos(self, desde: datetime, hasta: datetime, *, cursor=None, limite=100) -> PaginaEventos:
        return self._llamar("listar_eventos", {
            "desde": en_utc(desde).isoformat(), "hasta": en_utc(hasta).isoformat(), "cursor": cursor, "limite": limite,
        }, PaginaEventos)

    def consultar_historial(self, titular: str, hasta: datetime, *, cursor=None, limite=100) -> PaginaHistorial:
        return self._llamar("consultar_historial", {
            "identificadorFicticio": titular, "hasta": en_utc(hasta).isoformat(), "cursor": cursor, "limite": limite,
        }, PaginaHistorial)

    def leer_documento(self, documento_id: str) -> DocumentoFuente:
        return self._llamar("leer_documento", {"documentoId": documento_id}, DocumentoFuente)


@contextmanager
def abrir_mcp(org_id: str, fuentes: Path, *, timeout: float = 30, observador=None):
    entorno = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "LANG") if k in os.environ}
    entorno.update(HUELLADATA_MCP_ORG_ID=org_id, HUELLADATA_FUENTES_SINTETICAS=str(fuentes.resolve()))
    with subprocess.Popen(
        [sys.executable, "-m", "src.integraciones.servidor_mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", env=entorno,
    ) as proceso:
        cliente = ClienteMcp(proceso, org_id, timeout, observador)
        try:
            cliente.inicializar()
            yield cliente
        finally:
            proceso.stdin.close()
            try:
                proceso.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait()
            cliente._lector.join(timeout=2)
