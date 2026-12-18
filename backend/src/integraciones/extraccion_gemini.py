"""Adaptador del worker para extraer campos de documentos con Gemini (RF-02).

Usa una credencial propia (`GEMINI_EXTRACCION_API_KEY`), distinta de la clave de P3
que solo recibe la API (SD-14). Envía al proveedor únicamente el texto de las páginas
y el catálogo de finalidades; no envía titulares, IDs de evento ni datos de sesión.
La salida se valida localmente en `autorizaciones.extraccion`.
"""

from http.client import HTTPException
import json
import os
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .modelo import DocumentoFuente

PATRON_MODELO = re.compile(r"gemini-[a-zA-Z0-9.-]+")
TIMEOUT_SEGUNDOS = 35
REINTENTABLES = {429, 500, 503}
PAUSAS_REINTENTO = (2.0, 5.0)

_SOPORTE_FECHA = {
    "type": "object",
    "properties": {
        "valor": {"type": "string", "description": "YYYY-MM-DD, o cadena vacía si la fecha falta o es ilegible."},
        "pagina": {"type": "integer"},
        "cita": {"type": "string", "description": "Texto copiado literalmente de la página."},
    },
    "required": ["valor", "pagina", "cita"],
}


def esquema_salida(finalidades: tuple[str, ...]) -> dict:
    return {
        "type": "object",
        "properties": {
            "tipo": {"type": "string", "enum": ["AUTORIZACION", "REVOCACION", "NO_DETERMINABLE"]},
            "finalidades": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "valor": {"type": "string", "enum": list(finalidades)},
                        "pagina": {"type": "integer"},
                        "cita": {"type": "string"},
                    },
                    "required": ["valor", "pagina", "cita"],
                },
            },
            "desde": _SOPORTE_FECHA,
            "hasta": _SOPORTE_FECHA,
            "efectivaDesde": _SOPORTE_FECHA,
        },
        "required": ["tipo", "finalidades", "desde", "hasta", "efectivaDesde"],
    }


class ErrorExtraccion(RuntimeError):
    """Fallo técnico de configuración, red, timeout o formato. El código es interno."""

    def __init__(self, codigo: str):
        super().__init__(codigo)
        self.codigo = codigo


def construir_prompt(documento: DocumentoFuente, finalidades: tuple[str, ...]) -> str:
    paginas = "\n".join(f"[página {n}]\n{texto}" for n, texto in enumerate(documento.paginas, start=1))
    return (
        "Extrae los campos de un documento de autorización o revocación de tratamiento de datos "
        "personales. Usa EXCLUSIVAMENTE el texto del documento.\n"
        f"Finalidades permitidas: {', '.join(finalidades)}.\n"
        "Reglas:\n"
        "- tipo: AUTORIZACION si el titular autoriza un tratamiento, REVOCACION si retira una "
        "autorización, NO_DETERMINABLE si el texto no lo permite decidir.\n"
        "- Por cada finalidad autorizada o revocada, indica el valor del catálogo, la página y una "
        "cita copiada literalmente, sin cambios, de esa página.\n"
        "- desde y hasta son el inicio y el fin de la vigencia de una autorización; efectivaDesde es "
        "la fecha en que una revocación surte efecto.\n"
        "- Para cada fecha devuelve valor en formato YYYY-MM-DD y una cita literal que contenga esa "
        "fecha tal como aparece escrita. Si la fecha no aparece, está ilegible o no aplica, devuelve "
        "valor, cita como cadenas vacías y pagina 0. No deduzcas fechas del contexto.\n"
        f"Documento:\n{paginas}"
    )


def _transporte_http(url: str, cuerpo: dict, clave: str, timeout: float) -> dict:
    peticion = Request(url, data=json.dumps(cuerpo).encode("utf-8"),
                       headers={"Content-Type": "application/json"}, method="POST")
    peticion.add_unredirected_header("x-goog-api-key", clave)
    with urlopen(peticion, timeout=timeout) as respuesta:
        return json.load(respuesta)


class ExtractorGemini:
    def __init__(self, *, transporte=_transporte_http, pausas=PAUSAS_REINTENTO, entorno=None):
        self._transporte = transporte
        self._pausas = pausas
        self._entorno = os.environ if entorno is None else entorno

    def _configuracion(self) -> tuple[str, str]:
        clave = self._entorno.get("GEMINI_EXTRACCION_API_KEY", "").strip()
        modelo = self._entorno.get("GEMINI_EXTRACCION_MODEL", "").strip()
        if not clave:
            raise ErrorExtraccion("PROVEEDOR_NO_CONFIGURADO")
        if not PATRON_MODELO.fullmatch(modelo):
            raise ErrorExtraccion("MODELO_NO_CONFIGURADO")
        return clave, modelo

    @property
    def modelo(self) -> str | None:
        modelo = self._entorno.get("GEMINI_EXTRACCION_MODEL", "").strip()
        return modelo if PATRON_MODELO.fullmatch(modelo) else None

    def extraer(self, documento: DocumentoFuente, finalidades: tuple[str, ...]) -> dict:
        clave, modelo = self._configuracion()
        cuerpo = {
            "contents": [{"parts": [{"text": construir_prompt(documento, finalidades)}]}],
            "generationConfig": {"responseMimeType": "application/json",
                                 "responseSchema": esquema_salida(finalidades), "temperature": 0},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
        for intento in range(len(self._pausas) + 1):
            try:
                datos = self._transporte(url, cuerpo, clave, TIMEOUT_SEGUNDOS)
                break
            except HTTPError as exc:
                if exc.code in REINTENTABLES and intento < len(self._pausas):
                    sleep(self._pausas[intento])
                    continue
                raise ErrorExtraccion("ERROR_PROVEEDOR") from None
            except TimeoutError:
                raise ErrorExtraccion("TIMEOUT_PROVEEDOR") from None
            except (URLError, OSError, HTTPException):
                raise ErrorExtraccion("ERROR_CONEXION") from None
            except ValueError:
                raise ErrorExtraccion("RESPUESTA_INVALIDA") from None
        try:
            partes = datos["candidates"][0]["content"]["parts"]
            salida = json.loads("".join(p.get("text", "") for p in partes if not p.get("thought")))
        except (KeyError, IndexError, TypeError, ValueError):
            raise ErrorExtraccion("RESPUESTA_INVALIDA") from None
        if not isinstance(salida, dict):
            raise ErrorExtraccion("RESPUESTA_INVALIDA")
        return salida
