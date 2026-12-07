"""Prueba de acceso a Gemini con dos casos sintéticos y salida sanitizada."""

import json
import os
import re
import sys
from datetime import UTC, datetime
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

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
            continue
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            print(f"{name}: fallo de conexión o respuesta inválida.", file=sys.stderr)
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
