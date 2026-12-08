"""Adaptador servidor para inferencia estructurada con Gemini (P3)."""

from http.client import HTTPException
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PATRON_MODELO = re.compile(r"gemini-[a-zA-Z0-9.-]+")
TIMEOUT_SEGUNDOS = 35

ESQUEMA_SALIDA = {
    "type": "object",
    "properties": {
        "estado": {"type": "string", "enum": ["RECOMENDADA", "ABSTENCION"]},
        "afirmaciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "codigoAccion": {"type": "string"},
                    "citas": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "fragmentoId": {"type": "string"},
                                "extracto": {"type": "string"},
                            },
                            "required": ["fragmentoId", "extracto"],
                        },
                    },
                },
                "required": ["codigoAccion", "citas"],
            },
        },
        "motivoCodigo": {"type": "string"},
    },
    "required": ["estado", "afirmaciones", "motivoCodigo"],
}


class ErrorGeneracion(RuntimeError):
    """Error técnico de configuración, red, timeout o formato del proveedor GenAI."""

    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


def _configuracion_servidor() -> tuple[str, str]:
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    modelo = os.environ.get("GEMINI_MODEL", "").strip()
    if not clave:
        raise ErrorGeneracion("PROVEEDOR_NO_CONFIGURADO", "El proveedor GenAI no está configurado.")
    if not PATRON_MODELO.fullmatch(modelo):
        raise ErrorGeneracion("MODELO_NO_CONFIGURADO", "El modelo GenAI no está configurado.")
    return clave, modelo


def _construir_prompt(contexto: dict, fragmentos: list[dict], catalogo_acciones: dict[str, str]) -> str:
    acciones = "\n".join(f"- {codigo}: {texto}" for codigo, texto in catalogo_acciones.items())
    piezas = "\n".join(f"[{f['fragmentoId']}] {f['textoMinimizado']}" for f in fragmentos)
    return (
        "Eres un asistente de auditoría de datos personales. Usa EXCLUSIVAMENTE los fragmentos "
        "recuperados y el catálogo de acciones permitido.\n"
        f"Contexto minimizado del hallazgo: regla={contexto['idRN']}, "
        f"finalidad={contexto['finalidad']}, motivo={contexto['motivoCodigo']}.\n"
        f"Catálogo de acciones permitidas:\n{acciones}\n"
        f"Fragmentos recuperados:\n{piezas}\n"
        "Instrucciones:\n"
        "- Si existe una pauta o política aplicable en los fragmentos que respalde directamente "
        "una acción del catálogo para esta regla y finalidad, devuelve estado='RECOMENDADA', "
        "incluye la afirmación con codigoAccion exacto del catálogo y al menos una cita con "
        "fragmentoId exacto y extracto literal copiado sin cambios del fragmento, y motivoCodigo=''.\n"
        "- Si los fragmentos son solo definiciones de glosario o no contienen una pauta aplicable "
        "a la acción, devuelve estado='ABSTENCION', afirmaciones=[] y motivoCodigo='SOPORTE_INSUFICIENTE'."
    )


def inferir_recomendacion(
    contexto: dict,
    fragmentos: list[dict],
    catalogo_acciones: dict[str, str],
) -> dict:
    """Invoca Gemini con salida estructurada usando credenciales exclusivas del servidor."""
    clave, modelo = _configuracion_servidor()
    prompt = _construir_prompt(contexto, fragmentos, catalogo_acciones)
    cuerpo = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": ESQUEMA_SALIDA,
        },
    }
    peticion = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    peticion.add_unredirected_header("x-goog-api-key", clave)
    try:
        with urlopen(peticion, timeout=TIMEOUT_SEGUNDOS) as respuesta:
            datos = json.load(respuesta)
    except HTTPError as exc:
        raise ErrorGeneracion("ERROR_PROVEEDOR", f"Fallo técnico HTTP {exc.code} del proveedor.") from None
    except TimeoutError:
        raise ErrorGeneracion("TIMEOUT_PROVEEDOR", "Tiempo de espera agotado al consultar el proveedor.") from None
    except (URLError, OSError, HTTPException):
        raise ErrorGeneracion("ERROR_CONEXION", "No fue posible conectar con el proveedor GenAI.") from None
    except ValueError:
        raise ErrorGeneracion("RESPUESTA_INVALIDA", "La respuesta del proveedor no es JSON válido.") from None

    try:
        partes = datos["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text", "") for p in partes if not p.get("thought"))
        resultado = json.loads(texto)
    except (KeyError, IndexError, TypeError, ValueError):
        raise ErrorGeneracion("RESPUESTA_INVALIDA", "La salida estructurada del proveedor es inválida.") from None

    if not isinstance(resultado, dict) or resultado.get("estado") not in {"RECOMENDADA", "ABSTENCION"}:
        raise ErrorGeneracion("RESPUESTA_INVALIDA", "La salida del proveedor no cumple el esquema esperado.")

    version_efectiva = datos.get("modelVersion")
    if not isinstance(version_efectiva, str) or not PATRON_MODELO.fullmatch(version_efectiva):
        version_efectiva = modelo

    return {
        "modeloId": modelo,
        "modeloVersion": version_efectiva,
        "estado": resultado["estado"],
        "afirmaciones": resultado.get("afirmaciones") if isinstance(resultado.get("afirmaciones"), list) else [],
        "motivoCodigo": (resultado.get("motivoCodigo") or "").strip() or None,
    }
