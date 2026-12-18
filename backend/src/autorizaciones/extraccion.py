"""Validación y adaptación de extracciones documentales (RF-02, RN-03, RN-06).

Módulo puro: no llama al proveedor ni lee fuentes. Recibe la salida estructurada
de un extractor y el texto del documento, y solo conserva lo que una cita literal
del propio documento respalda. Una fecha sin respaldo queda desconocida (None),
nunca se infiere.
"""

from datetime import UTC, date, datetime
import re
import unicodedata

from ..integraciones.modelo import DocumentoFuente, ReferenciaEvidencia, RegistroDocumental

VERSION_EXTRACCION = "1"
FINALIDADES_EXTRAIBLES = ("FACTURACION", "PUBLICIDAD")
TIPOS = ("AUTORIZACION", "REVOCACION")
CAMPOS_FECHA = ("desde", "hasta", "efectivaDesde")
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}
_FECHA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_FECHA_TEXTO = re.compile(r"\b(\d{1,2}) de ([a-z]+) de (\d{4})\b")


def _normalizar(texto: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", texto).casefold().split())


def fechas_en(texto: str) -> set[date]:
    """Fechas escritas en el texto, en ISO (2026-10-01) o en español (1 de octubre de 2026)."""
    encontradas = set()
    normal = _normalizar(texto)
    for anio, mes, dia in _FECHA_ISO.findall(normal):
        try:
            encontradas.add(date(int(anio), int(mes), int(dia)))
        except ValueError:
            pass
    for dia, mes, anio in _FECHA_TEXTO.findall(normal):
        if mes in MESES:
            try:
                encontradas.add(date(int(anio), MESES[mes], int(dia)))
            except ValueError:
                pass
    return encontradas


def _cita_literal(documento: DocumentoFuente, soporte) -> tuple[int, str] | None:
    """Devuelve (página, cita) si la cita aparece literalmente en la página indicada."""
    if not isinstance(soporte, dict):
        return None
    pagina, cita = soporte.get("pagina"), soporte.get("cita")
    if not isinstance(pagina, int) or isinstance(pagina, bool) or not 1 <= pagina <= len(documento.paginas):
        return None
    if not isinstance(cita, str) or not cita.strip():
        return None
    if _normalizar(cita) not in _normalizar(documento.paginas[pagina - 1]):
        return None
    return pagina, cita


def _fecha_respaldada(documento: DocumentoFuente, soporte) -> tuple[datetime | None, dict | None]:
    """Acepta la fecha solo si su cita es literal y contiene esa misma fecha."""
    if not isinstance(soporte, dict) or not isinstance(soporte.get("valor"), str) or not soporte["valor"].strip():
        return None, None
    try:
        valor = date.fromisoformat(soporte["valor"].strip()[:10])
    except ValueError:
        return None, None
    literal = _cita_literal(documento, soporte)
    if literal is None or valor not in fechas_en(literal[1]):
        return None, None
    return datetime(valor.year, valor.month, valor.day, tzinfo=UTC), {"pagina": literal[0], "cita": literal[1]}


def validar_extraccion(documento: DocumentoFuente, salida: dict, *, modelo: str | None = None) -> dict:
    """Convierte la salida del extractor en un resultado sellable.

    estado EXTRAIDA: registro con los campos respaldados por citas literales.
    estado ABSTENCION: el documento no respalda un tipo y una finalidad válidos.
    """
    base = {"documentoId": documento.documentoId, "version": VERSION_EXTRACCION, "modelo": modelo,
            "paginas": len(documento.paginas)}
    if not isinstance(salida, dict):
        return {**base, "estado": "ABSTENCION", "motivo": "SALIDA_INVALIDA", "registro": None, "citas": []}
    tipo = salida.get("tipo")
    citas = []
    finalidades = []
    for soporte in salida.get("finalidades") or []:
        if not isinstance(soporte, dict) or soporte.get("valor") not in FINALIDADES_EXTRAIBLES:
            continue
        literal = _cita_literal(documento, soporte)
        if literal and soporte["valor"] not in finalidades:
            finalidades.append(soporte["valor"])
            citas.append({"campo": "finalidad", "valor": soporte["valor"], "pagina": literal[0], "cita": literal[1]})
    fechas = {}
    for campo in CAMPOS_FECHA:
        valor, cita = _fecha_respaldada(documento, salida.get(campo))
        fechas[campo] = valor
        if cita:
            citas.append({"campo": campo, "valor": valor.date().isoformat(), **cita})
    if tipo not in TIPOS or not finalidades:
        return {**base, "estado": "ABSTENCION", "motivo": "SOPORTE_INSUFICIENTE", "registro": None, "citas": citas}
    if tipo == "REVOCACION" and fechas["efectivaDesde"] is None:
        return {**base, "estado": "ABSTENCION", "motivo": "FECHA_REVOCACION_DESCONOCIDA", "registro": None, "citas": citas}
    desde, hasta = fechas["desde"], fechas["hasta"]
    if desde is not None and hasta is not None and hasta <= desde:
        hasta = None
    registro = RegistroDocumental(
        id=documento.documentoId, tipo=tipo, finalidades=tuple(finalidades),
        desde=desde if tipo == "AUTORIZACION" else None,
        hasta=hasta if tipo == "AUTORIZACION" else None,
        efectivaDesde=fechas["efectivaDesde"] if tipo == "REVOCACION" else None,
        evidencia=documento.evidencia,
    )
    return {**base, "estado": "EXTRAIDA", "motivo": None,
            "registro": registro.model_dump(mode="json"), "citas": citas}


def error_extraccion(documento_id: str, paginas: int, codigo: str, *, modelo: str | None = None) -> dict:
    """Resultado de un fallo técnico del extractor: sin registro y sin datos del proveedor."""
    return {"documentoId": documento_id, "version": VERSION_EXTRACCION, "modelo": modelo, "paginas": paginas,
            "estado": "ERROR", "motivo": codigo, "registro": None, "citas": []}


def adaptar_autorizacion(salida: dict) -> RegistroDocumental:
    """Adapta una salida estructurada mínima a RegistroDocumental (HD-009).

    `fechaInicio` es ISO 8601 UTC o None. None representa una fecha desconocida y se
    conserva, junto a la referencia del mismo documento.
    """
    inicio = salida.get("fechaInicio")
    desde = None
    if inicio is not None:
        desde = datetime.fromisoformat(inicio.replace("Z", "+00:00"))
        if desde.utcoffset() is None:
            raise ValueError("fechaInicio requiere zona horaria.")
        desde = desde.astimezone(UTC)
    return RegistroDocumental(
        id=salida["id"], tipo="AUTORIZACION", finalidades=(salida["finalidad"],), desde=desde,
        evidencia=ReferenciaEvidencia.model_validate(salida["evidencia"]),
    )
