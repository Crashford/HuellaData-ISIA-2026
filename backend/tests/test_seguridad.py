from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from apoyo import esquema_de_prueba
from src.api import crear_app
from src.persistencia import aplicar_migraciones, transaccion
from src.seguridad import Auditor, Sesion, crear_sesion, recurso_en_organizacion

AHORA = datetime(2026, 12, 7, 15, tzinfo=UTC)


class SeguridadTests(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())
        aplicar_migraciones()
        self.enterContext(patch("src.seguridad.ahora_utc", return_value=AHORA))
        vence = AHORA + timedelta(hours=1)
        self.auditor = crear_sesion(Sesion("auditor-A", "org-A", "AUDITOR"), vence)
        self.lector = crear_sesion(Sesion("lector-A", "org-A", "LECTOR"), vence)
        self.vencida = crear_sesion(Sesion("auditor-A", "org-A", "AUDITOR"), AHORA)

        app = crear_app()
        with transaccion() as conexion:
            conexion.execute("CREATE TABLE recursos_prueba (org_id text, id text, PRIMARY KEY (org_id, id))")
            conexion.execute("INSERT INTO recursos_prueba VALUES ('org-A', 'propio'), ('org-B', 'ajeno')")

        def buscar(org_id, recurso_id):
            with transaccion() as conexion:
                fila = conexion.execute(
                    "SELECT id FROM recursos_prueba WHERE org_id = %s AND id = %s",
                    (org_id, recurso_id),
                ).fetchone()
            return {"id": fila[0]} if fila else None

        @app.get("/recursos-prueba/{recurso_id}")
        def recurso(recurso_id: str, auditor: Auditor):
            return recurso_en_organizacion(auditor, recurso_id, buscar)

        self.cliente = self.enterContext(TestClient(app))

    def get(self, ruta, token=None, **headers):
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.cliente.get(ruta, headers=headers)

    def error(self, respuesta, estado, codigo):
        self.assertEqual(respuesta.status_code, estado)
        body = respuesta.json()
        self.assertEqual(set(body), {"codigo", "mensaje", "correlacionId"})
        self.assertTrue(body.pop("correlacionId"))
        self.assertEqual(body["codigo"], codigo)
        return body

    def test_401_sin_sesion_con_token_invalido_o_vencido(self):
        for token in (None, "no-emito-una-sesion", self.vencida):
            with self.subTest(token_presente=bool(token)):
                respuesta = self.get("/sesion", token)
                self.error(respuesta, 401, "SESION_REQUERIDA")
                self.assertEqual(respuesta.headers["www-authenticate"], "Bearer")

    def test_403_rol_insuficiente_aunque_se_envien_encabezados_de_rol(self):
        respuesta = self.get("/sesion", self.lector, **{"X-Role": "AUDITOR"})
        self.error(respuesta, 403, "ROL_INSUFICIENTE")

    def test_contexto_usa_la_organizacion_de_la_sesion(self):
        respuesta = self.get("/sesion", self.auditor, **{"X-Organization": "org-B"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(), {"actorId": "auditor-A", "orgId": "org-A", "rol": "AUDITOR"}
        )
        propio = self.get("/recursos-prueba/propio", self.auditor)
        self.assertEqual(propio.status_code, 200)
        self.assertEqual(propio.json(), {"id": "propio"})

    def test_404_uniforme_para_recurso_ajeno_o_inexistente(self):
        ajeno = self.get("/recursos-prueba/ajeno", self.auditor, **{"X-Organization": "org-B"})
        inexistente = self.get("/recursos-prueba/inexistente", self.auditor)
        self.assertEqual(
            self.error(ajeno, 404, "RECURSO_NO_ENCONTRADO"),
            self.error(inexistente, 404, "RECURSO_NO_ENCONTRADO"),
        )
