"""Comprobaciones SD-06 desde las conexiones de los propios servicios Compose."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic, sleep
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import psycopg
from psycopg import sql

from src.cumplimiento.corpus import publicar_corpus
from src.hallazgos.recomendaciones import SolicitudRecomendacion, generar_recomendacion
from src.persistencia import transaccion
from src.roles_db import TABLAS
from src.seguridad import Sesion, crear_sesion

FIXTURES = Path("/verificacion/fixtures")
DATOS = json.loads((FIXTURES / "auditoria_abc.json").read_text(encoding="utf-8"))
CORPUS = json.loads((FIXTURES / "corpus_p3.json").read_text(encoding="utf-8"))
SESION = Sesion("auditor-sintetico-sd06", DATOS["organizacionId"], "AUDITOR")
SQL_DENEGADO = "42501"


def identidad():
    with transaccion() as conexion:
        fila = conexion.execute(
            """
            SELECT current_user, session_user, rolsuper, rolcreatedb, rolcreaterole,
                   rolreplication, rolbypassrls,
                   has_database_privilege(current_user, current_database(), 'CREATE'),
                   has_schema_privilege(current_user, 'public', 'CREATE')
            FROM pg_roles WHERE rolname = current_user
            """
        ).fetchone()
        assert fila[0] == fila[1]
        return fila


def denegada(sentencia):
    try:
        with transaccion() as conexion, conexion.transaction(force_rollback=True):
            conexion.execute(sentencia)
    except psycopg.errors.InsufficientPrivilege as error:
        assert error.sqlstate == SQL_DENEGADO
        return
    raise AssertionError("La operación de control debía quedar denegada.")


def permisos(funcion, esperado):
    usuario, _, *privilegios = identidad()
    assert usuario == esperado
    if funcion == "migrador":
        assert privilegios == [False] * 5 + [True, True]
        with transaccion() as conexion, conexion.transaction(force_rollback=True):
            conexion.execute("CREATE TABLE public.sd06_sonda (id integer)")
            registro = conexion.execute("SELECT count(*) FROM public.migraciones").fetchone()[0]
            assert registro == 10
            conexion.execute("UPDATE public.migraciones SET digest = digest WHERE version = '001_base'")
        print(f"{funcion}: identidad {usuario}, DDL y registro autorizados en transacción revertida.")
        return

    assert privilegios == [False] * 7
    for sentencia in (
        "CREATE TABLE public.sd06_sonda (id integer)",
        "UPDATE public.migraciones SET digest = digest WHERE false",
        "SELECT version FROM public.migraciones",
        "SELECT nextval('public.recomendaciones_hallazgo_secuencia_seq')",
        "DELETE FROM public.eventos_ejecucion WHERE false",
    ):
        denegada(sentencia)
    if funcion == "api":
        denegada("UPDATE public.auditorias SET estado = estado WHERE false")
        denegada("DELETE FROM public.sesiones WHERE false")
        with transaccion() as conexion:
            conexion.execute("SELECT actor_id FROM public.sesiones WHERE false")
    else:
        denegada("SELECT actor_id FROM public.sesiones")
        denegada("UPDATE public.hallazgos SET estado = estado WHERE false")
        with transaccion() as conexion:
            conexion.execute("UPDATE public.auditorias SET estado = estado WHERE false")
    print(f"{funcion}: identidad {usuario}, 7 denegaciones 42501 y operación diferencial autorizada.")


def sembrar():
    for version in CORPUS["versiones"]:
        corpus, numero = version["corpusVersion"].split("@")
        publicar_corpus(version["orgId"], corpus, numero, version["fragmentos"])
    print(crear_sesion(SESION, datetime.now(UTC) + timedelta(minutes=10)))


def recorrido():
    token = sys.stdin.readline().strip()
    assert token

    def llamar(ruta, codigo, *, datos=None, clave=None, autenticar=True):
        headers = {"Authorization": f"Bearer {token}"} if autenticar else {}
        if datos is not None:
            headers["Content-Type"] = "application/json"
        if clave is not None:
            headers["Idempotency-Key"] = clave
        cuerpo = None if datos is None else json.dumps(datos).encode()
        try:
            with urlopen(Request("http://127.0.0.1:8000" + ruta, data=cuerpo, headers=headers), timeout=5) as resp:
                assert resp.status == codigo, (ruta, resp.status)
                return json.load(resp)
        except HTTPError as error:
            assert error.code == codigo, (ruta, error.code)
            return json.load(error)

    llamar("/auditorias", 401, datos=DATOS["solicitud"], clave="sin-sesion", autenticar=False)
    clave = uuid4().hex
    auditoria = llamar("/auditorias", 202, datos=DATOS["solicitud"], clave=clave)["auditoriaId"]
    assert llamar("/auditorias", 202, datos=DATOS["solicitud"], clave=clave)["auditoriaId"] == auditoria
    ruta = f"/auditorias/{auditoria}"
    limite = monotonic() + 35
    while monotonic() < limite:
        resultado = llamar(ruta, 200)
        hallazgos = llamar(f"/hallazgos?auditoriaId={auditoria}", 200)["hallazgos"]
        if hallazgos:
            break
        assert resultado["estado"] != "FALLIDA"
        sleep(0.25)
    else:
        raise AssertionError("El worker no proyectó el hallazgo dentro del plazo.")

    assert resultado["estado"] == "COMPLETADA_PARCIAL"
    assert len(resultado["evaluaciones"]) == 3
    hallazgo, = hallazgos
    assert hallazgo["estado"] == "PENDIENTE"
    assert llamar(ruta + "/reproducciones", 200, datos=llamar(ruta + "/paquete", 200))["coincide"]

    politica = CORPUS["versiones"][0]
    fragmento, = politica["fragmentos"]
    salida = {
        "modeloId": "modelo-sd06", "modeloVersion": "sintetica",
        "estado": "RECOMENDADA",
        "afirmaciones": [{
            "codigoAccion": CORPUS["catalogoAcciones"][0]["codigoAccion"],
            "citas": [{"fragmentoId": fragmento["fragmentoId"], "extracto": fragmento["textoMinimizado"]}],
        }],
    }
    with patch("src.hallazgos.recomendaciones.inferir_recomendacion", return_value=salida) as inferir:
        recomendacion = generar_recomendacion(
            SESION, UUID(hallazgo["hallazgoId"]), SolicitudRecomendacion(corpusVersion=politica["corpusVersion"]),
        )
        inferir.assert_called_once()
    assert recomendacion["estado"] == "RECOMENDADA"
    ruta_hallazgo = f"/hallazgos/{hallazgo['hallazgoId']}"
    historial, = llamar(ruta_hallazgo + "/recomendaciones", 200)["recomendaciones"]
    assert historial["ejecucionP3Id"] == str(recomendacion["ejecucionP3Id"])

    evaluacion = next(f for f in resultado["evaluaciones"] if f["evaluacionId"] == hallazgo["evaluacionId"])
    revision = llamar(ruta_hallazgo + "/revisiones", 201, datos={
        "versionEsperada": hallazgo["version"], "decision": "CERRAR",
        "motivo": "Revisión sintética SD-06", "evidenciaIds": evaluacion["evidenciaIds"],
    })
    assert revision["estado"] == "CERRADO" and revision["actorId"] == SESION.actor_id
    tipos = {evento["tipo_evento"] for evento in llamar(ruta + "/trazas", 200)["eventos"]}
    assert {"TRABAJO_INICIADO", "TRABAJO_FINALIZADO", "GENAI_RESULTADO"} <= tipos
    print("Recorrido aprobado: 401, 202 idempotente, worker terminal con 3 evaluaciones, P2, P3 local, cierre 201 y trazas.")


def huella():
    with transaccion() as conexion:
        filas = [
            (tabla, conexion.execute(sql.SQL(
                "SELECT array_agg(to_jsonb(t)::text ORDER BY to_jsonb(t)::text) FROM {} t"
            ).format(sql.Identifier("public", tabla))).fetchone()[0])
            for tabla in TABLAS
        ]
        estado_secuencia = conexion.execute(
            "SELECT last_value, is_called FROM public.recomendaciones_hallazgo_secuencia_seq"
        ).fetchone()
    print(sha256(json.dumps([filas, estado_secuencia]).encode()).hexdigest())


if __name__ == "__main__":
    caso, *args = sys.argv[1:]
    acciones = {"identidad": lambda: print(identidad()[0]), "permisos": permisos,
                "sembrar": sembrar, "recorrido": recorrido, "huella": huella}
    acciones[caso](*args)
