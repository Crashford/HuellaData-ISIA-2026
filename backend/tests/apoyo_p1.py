"""Soporte de pruebas P1 con sesiones, API y procesos del prototipo."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from apoyo import esquema_de_prueba
from src.api import crear_app
from src.persistencia import aplicar_migraciones
from src.seguridad import Sesion, crear_sesion

RUTA_DATOS = Path(__file__).resolve().parent / "fixtures" / "auditoria_abc.json"
DATOS = json.loads(RUTA_DATOS.read_text(encoding="utf-8"))
SOLICITUD = DATOS["solicitud"]
ORGANIZACION = DATOS["organizacionId"]
ENTORNO_P1 = {"HUELLADATA_FUENTES_SINTETICAS": str(RUTA_DATOS)}
ESTADOS_TERMINALES = {"COMPLETADA", "COMPLETADA_PARCIAL", "FALLIDA"}


@contextmanager
def proceso(modulo, **opciones):
    argumentos = opciones.pop("argumentos", ())
    entorno = opciones.pop("entorno", {})
    hijo = subprocess.Popen(
        [sys.executable, "-m", modulo, *argumentos],
        env={**os.environ, **ENTORNO_P1, "HUELLADATA_MCP_ORG_ID": ORGANIZACION, **entorno},
        stderr=subprocess.DEVNULL,
        **opciones,
    )
    try:
        yield hijo
    finally:
        if hijo.poll() is None:
            hijo.terminate()
            try:
                hijo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                hijo.kill()
                hijo.wait()
        for stream in (hijo.stdin, hijo.stdout):
            if stream is not None:
                stream.close()


class PruebaAuditoriaP1(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())
        self.enterContext(patch.dict(os.environ, ENTORNO_P1))
        aplicar_migraciones()
        vence = datetime.now(UTC) + timedelta(hours=1)
        auditor = crear_sesion(Sesion("auditor-sim", ORGANIZACION, "AUDITOR"), vence)
        lector = crear_sesion(Sesion("lector-sim", ORGANIZACION, "LECTOR"), vence)
        self.auditor = {"Authorization": f"Bearer {auditor}"}
        self.lector = {"Authorization": f"Bearer {lector}"}
        self.cliente = self.enterContext(TestClient(crear_app()))

    def solicitar(self, clave="auditoria-sintetica", solicitud=None):
        return self.cliente.post(
            "/auditorias",
            json=SOLICITUD if solicitud is None else solicitud,
            headers={**self.auditor, "Idempotency-Key": clave},
        )

    def aceptar(self, clave="auditoria-sintetica", solicitud=None):
        respuesta = self.solicitar(clave, solicitud)
        self.assertEqual(
            respuesta.status_code,
            202,
            "POST /auditorias debe aceptar la solicitud.",
        )
        auditoria_id = respuesta.json()["auditoriaId"]
        self.assertTrue(auditoria_id)
        self.assertEqual(respuesta.headers["Location"], f"/auditorias/{auditoria_id}")
        return auditoria_id

    def consultar(self, ruta, **parametros):
        respuesta = self.cliente.get(ruta, headers=self.auditor, params=parametros)
        self.assertEqual(respuesta.status_code, 200, ruta)
        return respuesta.json()

    def esperar(self, consulta, verificar, limite=30):
        plazo = monotonic() + limite
        while True:
            resultado = consulta()
            if verificar(resultado):
                return resultado
            if monotonic() >= plazo:
                self.fail("La operación de P1 no concluyó dentro del plazo de la prueba.")
            sleep(0.2)

    def ejecutar_auditoria(self, *, ruta_fuentes=RUTA_DATOS):
        auditoria_id = self.aceptar()
        self.enterContext(proceso(
            "src.worker", stdout=subprocess.DEVNULL, entorno={
                "HUELLADATA_REINTENTOS_SEGUNDOS": "0,0",
                "HUELLADATA_FUENTES_SINTETICAS": str(ruta_fuentes),
            },
        ))
        auditoria = self.esperar(
            lambda: self.consultar(f"/auditorias/{auditoria_id}"),
            lambda datos: datos["estado"] in ESTADOS_TERMINALES,
        )
        self.assertEqual(auditoria["estado"], "COMPLETADA_PARCIAL")
        return auditoria_id, auditoria
