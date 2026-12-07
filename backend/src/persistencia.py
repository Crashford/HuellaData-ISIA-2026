"""Conexiones transaccionales y migraciones SQL versionadas."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import psycopg

DIRECTORIO_MIGRACIONES = Path(__file__).resolve().parents[1] / "migrations"
BLOQUEO_MIGRACIONES = 734059021


@contextmanager
def transaccion(*, application_name: str = "huelladata") -> Iterator[psycopg.Connection]:
    with psycopg.connect(connect_timeout=3, application_name=application_name) as conexion:
        yield conexion


def aplicar_migraciones(directorio: Path = DIRECTORIO_MIGRACIONES) -> list[str]:
    archivos = sorted(directorio.glob("[0-9][0-9][0-9]_*.sql"))
    if not archivos:
        raise RuntimeError("No se encontraron migraciones SQL.")

    aplicadas = []
    with transaccion(application_name="huelladata-migraciones") as conexion:
        conexion.execute("SELECT pg_advisory_xact_lock(%s)", (BLOQUEO_MIGRACIONES,))
        conexion.execute(
            """
            CREATE TABLE IF NOT EXISTS migraciones (
                version text PRIMARY KEY,
                digest text NOT NULL,
                aplicada_en timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        existentes = dict(conexion.execute("SELECT version, digest FROM migraciones"))
        if existentes.keys() - {archivo.stem for archivo in archivos}:
            raise RuntimeError("Faltan archivos de migraciones ya aplicadas.")
        for archivo in archivos:
            contenido = archivo.read_text(encoding="utf-8")
            digest = sha256(contenido.encode("utf-8")).hexdigest()
            if archivo.stem in existentes:
                if existentes[archivo.stem] != digest:
                    raise RuntimeError(f"Se modificó una migración aplicada: {archivo.stem}.")
                continue
            conexion.execute(contenido)
            conexion.execute(
                "INSERT INTO migraciones (version, digest) VALUES (%s, %s)", (archivo.stem, digest)
            )
            aplicadas.append(archivo.stem)
    return aplicadas


if __name__ == "__main__":
    versiones = aplicar_migraciones()
    print("Migraciones aplicadas: " + ", ".join(versiones) if versiones else "Esquema al día.")
