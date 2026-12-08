"""Recuperación RAG versionada por organización y versión de corpus (BC-04)."""

from ..seguridad import ErrorAcceso
from .corpus import cargar_fragmentos_corpus


def _coincide_contexto(fragmento: dict, id_rn: str, finalidad: str) -> bool:
    for regla in fragmento.get("aplicabilidad") or ():
        if regla.get("idRN") == id_rn and regla.get("finalidad", "").upper() == finalidad.upper():
            return True
    termino = finalidad.strip().lower()
    if not termino:
        return True
    return (
        termino in fragmento["localizador"].lower()
        or termino in fragmento["textoMinimizado"].lower()
    )


def recuperar_fragmentos(
    org_id: str,
    corpus_version: str,
    *,
    id_rn: str,
    finalidad: str,
    motivo_codigo: str,
) -> list[dict]:
    """Recupera fragmentos versionados del corpus autorizado para la organización."""
    del motivo_codigo  # Disponible para criterios futuros de ranking.
    fragmentos = cargar_fragmentos_corpus(org_id, corpus_version)
    if fragmentos is None:
        raise ErrorAcceso(
            422,
            "CORPUS_NO_DISPONIBLE",
            "La versión de corpus indicada no existe o no está autorizada para la organización.",
        )
    seleccionados = [f for f in fragmentos if _coincide_contexto(f, id_rn, finalidad)]
    return seleccionados
