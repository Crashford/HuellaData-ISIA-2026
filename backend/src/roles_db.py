"""Aprovisionamiento del PostgreSQL dedicado de Compose y permisos de aplicación."""

import argparse
import os
import re

import psycopg
from psycopg import sql

from .persistencia import BLOQUEO_MIGRACIONES, aplicar_migraciones, transaccion

API = {
    "sesiones": "SELECT (token_digest, actor_id, org_id, rol, expira_en, revocada_en)",
    "auditorias": "SELECT, INSERT, UPDATE (terminada_en)",
    "trabajos_auditoria": "INSERT (org_id, auditoria_id)",
    "outbox_auditoria": "INSERT",
    "coberturas": "SELECT (org_id, auditoria_id, cobertura_id, fuente_id, ambito, desde, hasta, estado, error_codigo, evidencia_expira_en, items)",
    "eventos_ejecucion": "SELECT, INSERT",
    "snapshots_auditoria": "SELECT",
    "evaluaciones_auditoria": "SELECT",
    "reproducciones_auditoria": "INSERT",
    "hallazgos": "SELECT, UPDATE (estado, version)",
    "revisiones_hallazgo": "SELECT, INSERT",
    "outbox_hallazgos": "INSERT",
    "corpus_versiones": "SELECT",
    "corpus_fragmentos": "SELECT",
    "recomendaciones_hallazgo": "SELECT, INSERT",
}
WORKER = {
    "auditorias": "SELECT, UPDATE (estado, terminada_en)",
    "trabajos_auditoria": "SELECT, UPDATE (intento, generacion, ejecucion_id, lease_hasta, disponible_en)",
    "outbox_auditoria": "SELECT, INSERT, UPDATE (entregado_en)",
    "coberturas": "SELECT, INSERT, UPDATE (estado, cursor_confirmado, intentos, error_codigo, items, fallos_consecutivos)",
    "eventos_ejecucion": "SELECT, INSERT",
    "snapshots_auditoria": "SELECT, INSERT",
    "evaluaciones_auditoria": "SELECT, INSERT",
    "finalizaciones_procesadas": "SELECT (evento_id), INSERT (evento_id)",
    "hallazgos": "SELECT (evaluacion_id), INSERT (org_id, auditoria_id, evaluacion_id)",
}
TABLAS = sorted(API.keys() | WORKER.keys() | {"migraciones"})
SECUENCIA = "recomendaciones_hallazgo_secuencia_seq"


def nombre_rol(variable: str) -> str:
    nombre = os.environ[variable]
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", nombre) or nombre.startswith("pg_"):
        raise ValueError(f"Nombre de rol inválido en {variable}.")
    return nombre


def preparar() -> None:
    inicial = nombre_rol("PGUSER")
    funciones = ("MIGRACIONES", "API", "WORKER")
    nombres = [nombre_rol(f"HUELLADATA_DB_{f}_USER") for f in funciones]
    claves = [os.environ[f"HUELLADATA_DB_{f}_PASSWORD"] for f in funciones]
    if len({inicial, *nombres}) != 4 or len({os.environ["PGPASSWORD"], *claves}) != 4:
        raise ValueError("Las cuatro funciones requieren usuarios y credenciales distintos.")
    if not all(clave.strip() for clave in claves):
        raise ValueError("Las credenciales de los roles deben estar definidas.")

    migrador, api, worker = map(sql.Identifier, nombres)
    with transaccion(application_name="huelladata-roles-db") as conexion:
        conexion.execute("SELECT pg_advisory_xact_lock(%s)", (BLOQUEO_MIGRACIONES,))
        base = sql.Identifier(conexion.info.dbname)
        for nombre, clave in zip(nombres, claves, strict=True):
            fila = conexion.execute(
                """
                SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
                       OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member = pg_roles.oid)
                FROM pg_roles WHERE rolname = %s
                """,
                (nombre,),
            ).fetchone()
            if fila and fila[0]:
                raise ValueError("Un rol solicitado ya tiene privilegios administrativos o membresías.")
            operacion = sql.SQL("ALTER ROLE") if fila else sql.SQL("CREATE ROLE")
            conexion.execute(sql.SQL("{} {} LOGIN NOINHERIT PASSWORD {}").format(
                operacion, sql.Identifier(nombre), sql.Literal(clave),
            ))

        conexion.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC, {}, {}, {}").format(
            base, migrador, api, worker,
        ))
        conexion.execute(sql.SQL("GRANT CONNECT, CREATE ON DATABASE {} TO {}").format(base, migrador))
        conexion.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(base, api, worker))
        conexion.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM PUBLIC, {}, {}, {}").format(migrador, api, worker))
        conexion.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(migrador))
        conexion.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}, {}").format(api, worker))
        for tabla in TABLAS:
            propietario = conexion.execute(
                """
                SELECT pg_get_userbyid(c.relowner) FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relname = %s AND c.relkind = 'r'
                """,
                (tabla,),
            ).fetchone()
            if propietario == (inicial,):
                conexion.execute(sql.SQL("ALTER TABLE {} OWNER TO {}").format(
                    sql.Identifier("public", tabla), migrador,
                ))
            elif propietario and propietario != (nombres[0],):
                raise ValueError(f"Propietario inesperado de public.{tabla}.")


def aplicar_permisos() -> None:
    api = sql.Identifier(nombre_rol("HUELLADATA_DB_API_USER"))
    worker = sql.Identifier(nombre_rol("HUELLADATA_DB_WORKER_USER"))
    with transaccion(application_name="huelladata-permisos-db") as conexion:
        conexion.execute("SELECT pg_advisory_xact_lock(%s)", (BLOQUEO_MIGRACIONES,))
        for tabla in TABLAS:
            objeto = sql.Identifier("public", tabla)
            conexion.execute(sql.SQL("REVOKE ALL ON TABLE {} FROM PUBLIC, {}, {}").format(objeto, api, worker))
            # REVOKE sobre la tabla también elimina las concesiones del mismo tipo por columna.
            for permisos, rol in ((API.get(tabla), api), (WORKER.get(tabla), worker)):
                if permisos:
                    conexion.execute(sql.SQL("GRANT {} ON TABLE {} TO {}").format(sql.SQL(permisos), objeto, rol))
        conexion.execute(sql.SQL("REVOKE ALL ON SEQUENCE {} FROM PUBLIC, {}, {}").format(
            sql.Identifier("public", SECUENCIA), api, worker,
        ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=("preparar", "migrar"))
    accion = parser.parse_args().accion
    try:
        if accion == "preparar":
            preparar()
            print("Roles y propiedad de objetos preparados.")
        else:
            versiones = aplicar_migraciones()
            aplicar_permisos()
            print(f"Esquema validado. Migraciones nuevas: {len(versiones)}. Permisos aplicados.")
    except psycopg.Error as error:
        raise SystemExit(f"Falló la configuración PostgreSQL ({error.sqlstate or 'conexión'}).") from None


if __name__ == "__main__":
    main()
