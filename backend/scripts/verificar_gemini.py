"""Prueba de acceso a Gemini con dos casos sintéticos y salida sanitizada."""

import gzip
import json
import os
import re
import sys
from datetime import UTC, datetime
from html import escape
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote, quote_plus
from urllib.request import Request, urlopen

LOG_DIAGNOSTICO = "gemini-t001.local.log"
REDACTADO = "[REDACTADO]"
TOKENS = re.compile(
    r"\b(?:AIza[\w-]{35}|gh[pousr]_[\w-]{30,}|github_pat_[\w-]{30,}|sk-(?:proj-)?[\w-]{24,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+)\b", re.ASCII,
)
URL_PRIVADA = re.compile(r"""\b[\w+.-]+://[^\s/<>"'@]+:[^\s/<>"'@]+@[^\s<>"']+""")
CAMPO_TEXTO = re.compile(
    r"""(?i)(?P<nombre>\b[\w.-]+(?:[ _-](?:key|token|secret|password|headers))?)["']?\s*[:=]\s*"""
    r"""(?P<valor>(?:Bearer|Basic)\s+[\w.~+/-]+=*|"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|[^\s<>&,;]+)"""
)

SCHEMA = {
    "type": "object",
    "properties": {
        "estado": {"type": "string", "enum": ["RECOMENDADA", "ABSTENCION"]},
        "accion": {"type": "string"},
        "fragmento_id": {"type": "string"},
        "extracto": {"type": "string"},
        "motivo": {"type": "string"},
    },
    "required": ["estado", "accion", "fragmento_id", "extracto", "motivo"],
}

CASES = (
    (
        "politica",
        "POL-SIM-01",
        "Antes de decidir la acción correctiva por un envío publicitario, compruebe que exista una autorización vigente para publicidad.",
        "RECOMENDADA",
    ),
    (
        "glosario",
        "GLO-SIM-01",
        "Publicidad: comunicación cuyo propósito es promocionar productos o servicios.",
        "ABSTENCION",
    ),
)


def campo_privado(nombre):
    normalizado = re.sub(r"[^a-z0-9]", "", nombre.lower())
    return normalizado in {
        "authorization", "proxyauthorization", "cookie", "setcookie", "credentials", "key",
        "requestheaders", "dotenv", "envfile", "pguser", "pgdatabase",
    } or normalizado.endswith((
        "apikey", "token", "secret", "secretkey", "secretaccesskey", "password", "passwd",
        "privatekey", "credentials", "connectionstring", "databaseurl", "dbuser", "requestheaders",
    ))


def secretos_del_proceso():
    valores = set()
    for nombre, valor in os.environ.items():
        if valor.strip() and campo_privado(nombre):
            for variante in {valor, valor.strip()}:
                valores.update((
                    variante, quote(variante, safe=""), quote_plus(variante), escape(variante),
                    json.dumps(variante)[1:-1],
                ))
    return sorted(valores, key=len, reverse=True)


def enmascarar_texto(texto, secretos):
    def reemplazar_campo(match):
        if not campo_privado(match["nombre"]):
            return match[0]
        return match[0][:match.start("valor") - match.start()] + REDACTADO

    texto = URL_PRIVADA.sub(REDACTADO, texto)
    for valor in secretos:
        texto = texto.replace(valor, REDACTADO)
    texto = CAMPO_TEXTO.sub(reemplazar_campo, texto)
    return TOKENS.sub(REDACTADO, texto)


def enmascarar_json(valor, secretos):
    if isinstance(valor, dict):
        return {
            enmascarar_texto(k, secretos): REDACTADO if campo_privado(k) else enmascarar_json(v, secretos)
            for k, v in valor.items()
        }
    if isinstance(valor, list):
        return [enmascarar_json(item, secretos) for item in valor]
    if isinstance(valor, str):
        return enmascarar_texto(valor, secretos)
    return valor


def registrar_error_http(caso, modelo, error):
    secretos = secretos_del_proceso()
    with error:
        cuerpo = error.read()
    encabezados = error.headers
    if encabezados.get("Content-Encoding", "").lower() == "gzip":
        cuerpo = gzip.decompress(cuerpo)
    codificacion = encabezados.get_content_charset() or "utf-8"
    try:
        texto = cuerpo.decode(codificacion, errors="surrogateescape")
    except (LookupError, UnicodeError):
        texto = cuerpo.decode("utf-8", errors="surrogateescape")
    try:
        datos = json.loads(texto)
    except ValueError:
        tipo, contenido = "texto", enmascarar_texto(texto, secretos)
    else:
        tipo, contenido = "json", enmascarar_json(datos, secretos)
    diagnostico = {
        "fecha_hora": datetime.now(UTC).isoformat(),
        "caso": caso,
        "modelo_solicitado": modelo,
        "codigo_http": error.code,
        "motivo_http": enmascarar_texto(str(error.reason), secretos),
        "encabezados_respuesta": [
            [enmascarar_texto(nombre, secretos), REDACTADO if campo_privado(nombre) else enmascarar_texto(valor, secretos)]
            for nombre, valor in encabezados.raw_items()
        ],
        "tipo_cuerpo": tipo,
        "cuerpo": contenido,
    }
    descriptor = os.open(LOG_DIAGNOSTICO, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(diagnostico) + "\n")


def infer(key, model, fragment_id, fragment):
    prompt = (
        "Caso sintético: un CRM registró un envío publicitario. La autorización disponible "
        "solo cubría facturación. Usa exclusivamente el fragmento siguiente. Si fundamenta "
        "la acción de verificar la autorización para publicidad, devuelve RECOMENDADA, "
        "accion VERIFICAR_AUTORIZACION_PUBLICIDAD, el identificador, una cita literal y "
        "motivo vacío. Si el fragmento carece de una pauta aplicable, devuelve ABSTENCION "
        "con motivo SOPORTE_INSUFICIENTE y accion, fragmento_id y extracto vacíos. "
        f"Fragmento [{fragment_id}]: {fragment}"
    )
    data = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
        },
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("x-goog-api-key", key)
    with urlopen(request, timeout=35) as response:
        payload = json.load(response)
    parts = payload["candidates"][0]["content"]["parts"]
    result = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))
    return payload.get("modelVersion") or model, result


def valid_output(result, expected, fragment_id, fragment):
    fields = SCHEMA["required"]
    if not isinstance(result, dict) or set(result) != set(fields):
        return False
    if not all(isinstance(result[field], str) for field in fields):
        return False
    if result["estado"] != expected:
        return False
    if expected == "ABSTENCION":
        return result["motivo"] == "SOPORTE_INSUFICIENTE" and not any(
            result[field] for field in ("accion", "fragmento_id", "extracto")
        )
    return (
        result["accion"] == "VERIFICAR_AUTORIZACION_PUBLICIDAD"
        and result["fragmento_id"] == fragment_id
        and bool(result["extracto"].strip())
        and result["extracto"] in fragment
        and not result["motivo"]
    )


def main():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "").strip()
    if not key:
        print("BLOQUEADA: GEMINI_API_KEY ausente en el proceso servidor.", file=sys.stderr)
        return 2
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]+", model):
        print("BLOQUEADA: configura GEMINI_MODEL con el modelo autorizado.", file=sys.stderr)
        return 2

    passed = True
    for name, fragment_id, fragment, expected in CASES:
        started = monotonic()
        try:
            effective_model, result = infer(key, model, fragment_id, fragment)
            valid = valid_output(result, expected, fragment_id, fragment)
        except HTTPError as exc:
            print(f"{name}: fallo técnico HTTP {exc.code}.", file=sys.stderr)
            passed = False
            try:
                registrar_error_http(name, model, exc)
            except (OSError, EOFError, HTTPException):
                print(f"{name}: no se pudo guardar el diagnóstico HTTP.", file=sys.stderr)
            continue
        except (URLError, OSError, HTTPException):
            print(f"{name}: fallo de conexión sin respuesta HTTP de error.", file=sys.stderr)
            passed = False
            continue
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            print(f"{name}: respuesta HTTP sin una salida válida del modelo.", file=sys.stderr)
            passed = False
            continue
        if not valid:
            print(f"{name}: salida distinta del resultado esperado.", file=sys.stderr)
            passed = False
            continue
        safe_model = model
        if isinstance(effective_model, str) and re.fullmatch(r"gemini-[a-zA-Z0-9.-]+", effective_model):
            safe_model = effective_model
        print(json.dumps({
            "fecha_hora": datetime.now(UTC).isoformat(),
            "caso": name,
            "modelo": safe_model,
            "estado": expected,
            "duracion_ms": round((monotonic() - started) * 1000),
        }))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
