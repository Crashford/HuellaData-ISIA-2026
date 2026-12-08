"""Gestión del corpus versionado y catálogo de acciones de P3 (BC-04)."""

from hashlib import sha256

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..persistencia import transaccion

CAMPOS_FRAGMENTO_PUBLICO = (
    "documentoId",
    "versionDocumento",
    "fragmentoId",
    "localizador",
    "textoMinimizado",
    "hash",
)

CATALOGO_ACCIONES: dict[str, str] = {
    "VERIFICAR_AUTORIZACION_PUBLICIDAD": (
        "Verificar si existe una autorización vigente para la finalidad publicitaria del envío."
    ),
}


def catalogo_acciones() -> dict[str, str]:
    """Devuelve el catálogo aprobado de códigos y textos de acción."""
    return dict(CATALOGO_ACCIONES)


def huella_texto(texto: str) -> str:
    return sha256(texto.encode("utf-8")).hexdigest()


def fragmento_publico(fragmento: dict) -> dict:
    return {campo: fragmento[campo] for campo in CAMPOS_FRAGMENTO_PUBLICO}


def publicar_corpus(
    org_id: str,
    corpus_id: str,
    version: str,
    fragmentos: list[dict],
) -> str:
    """Publica o asegura una versión inmutable de corpus para una organización."""
    corpus_version = f"{corpus_id}@{version}"
    with transaccion() as conexion:
        conexion.execute(
            """
            INSERT INTO corpus_versiones (org_id, corpus_version, corpus_id, version)
            VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING
            """,
            (org_id, corpus_version, corpus_id, version),
        )
        for f in fragmentos:
            texto = f["textoMinimizado"]
            digest = f.get("hash") or huella_texto(texto)
            if digest != huella_texto(texto):
                raise ValueError("La huella del fragmento no coincide con su texto minimizado.")
            conexion.execute(
                """
                INSERT INTO corpus_fragmentos (
                    org_id, corpus_version, documento_id, version_documento, fragmento_id,
                    localizador, texto_minimizado, hash, tipo, aplicabilidad
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    org_id, corpus_version, f["documentoId"], f["versionDocumento"],
                    f["fragmentoId"], f["localizador"], texto, digest,
                    f["tipo"], Jsonb(f.get("aplicabilidad", [])),
                ),
            )
    return corpus_version


def cargar_fragmentos_corpus(org_id: str, corpus_version: str) -> list[dict] | None:
    """Carga los fragmentos de una versión publicada de corpus de la organización."""
    with transaccion() as conexion, conexion.cursor(row_factory=dict_row) as cursor:
        existe = cursor.execute(
            "SELECT 1 FROM corpus_versiones WHERE org_id = %s AND corpus_version = %s",
            (org_id, corpus_version),
        ).fetchone()
        if existe is None:
            return None
        filas = cursor.execute(
            """
            SELECT documento_id AS "documentoId", version_documento AS "versionDocumento",
                   fragmento_id AS "fragmentoId", localizador,
                   texto_minimizado AS "textoMinimizado", hash, tipo, aplicabilidad
            FROM corpus_fragmentos
            WHERE org_id = %s AND corpus_version = %s
            ORDER BY fragmento_id
            """,
            (org_id, corpus_version),
        ).fetchall()
    for fila in filas:
        if fila["hash"] != huella_texto(fila["textoMinimizado"]):
            raise ValueError("Integridad comprometida en fragmento del corpus.")
    return filas
