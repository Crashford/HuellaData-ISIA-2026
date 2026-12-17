"""Pruebas de aislamiento multi-organización, denegación MCP y sanitización de trazas (T028)."""

from datetime import UTC, datetime, timedelta
from importlib import import_module
import json
import os
from queue import Empty, Queue
import subprocess
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from apoyo_p1 import ORGANIZACION, RUTA_DATOS, proceso
from apoyo_p3 import PruebaRecomendacion, VERSION_GLOSARIO, VERSION_POLITICA, fragmentos, propuesta
from src.persistencia import transaccion
from src.seguridad import Sesion, crear_sesion


class AislamientoYPrivacidadTests(PruebaRecomendacion):
    def test_20_accesos_cruzados_denegados_con_404_uniforme(self):
        # Genera paquete P2 y una recomendación P3 en ORG-SIM para cubrir todas las rutas.
        paquete = self.consultar(f"/auditorias/{self.auditoria_id}/paquete")
        self.dobles()
        self.assert_recomendacion(self.recomendar(), VERSION_POLITICA)

        token_ajeno = crear_sesion(
            Sesion("auditor-ajeno", "ORG-AJENA", "AUDITOR"),
            datetime.now(UTC) + timedelta(minutes=10),
        )
        ajeno = {"Authorization": f"Bearer {token_ajeno}"}
        inexistente_aud = uuid4().hex

        referencia_404 = self.cliente.get(f"/auditorias/{inexistente_aud}", headers=ajeno)
        self.assertEqual(referencia_404.status_code, 404)
        esperado = (referencia_404.json()["codigo"], referencia_404.json()["mensaje"])

        revision_body = {
            "versionEsperada": self.hallazgo["version"],
            "decision": "REVISAR",
            "motivo": "Intento cruzado.",
            "evidenciaIds": self.evaluacion["evidenciaIds"],
        }

        intentos = [
            ("GET", f"/auditorias/{self.auditoria_id}", None),
            ("GET", f"/auditorias/{self.auditoria_id}?limite=1", None),
            ("GET", f"/auditorias/{self.auditoria_id}?cursor=0", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas?etapa=P1", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas?etapa=P2", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas?etapa=P3", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas?origen=AGENTE", None),
            ("GET", f"/auditorias/{self.auditoria_id}/trazas?origen=BACKEND", None),
            ("GET", f"/auditorias/{self.auditoria_id}/paquete", None),
            ("POST", f"/auditorias/{self.auditoria_id}/reproducciones", paquete),
            ("GET", f"/hallazgos?auditoriaId={self.auditoria_id}", None),
            ("GET", f"/hallazgos?auditoriaId={self.auditoria_id}&limite=1", None),
            ("POST", f"{self.ruta_hallazgo}/revisiones", revision_body),
            ("POST", f"{self.ruta_hallazgo}/revisiones", {**revision_body, "decision": "CERRAR"}),
            ("POST", self.ruta, {"corpusVersion": VERSION_POLITICA}),
            ("POST", self.ruta, {"corpusVersion": VERSION_GLOSARIO}),
            ("GET", self.ruta, None),
            ("GET", f"{self.ruta}?limite=1", None),
            ("GET", f"{self.ruta}?cursor=0", None),
        ]
        self.assertEqual(len(intentos), 20)

        for indice, (metodo, ruta, cuerpo) in enumerate(intentos, start=1):
            with self.subTest(intento=indice, metodo=metodo, ruta=ruta):
                respuesta = self.cliente.request(metodo, ruta, headers=ajeno, json=cuerpo)
                self.assertEqual(respuesta.status_code, 404, respuesta.text)
                datos = respuesta.json()
                self.assertEqual((datos["codigo"], datos["mensaje"]), esperado)
        self.assertTrue(self.consultar(f"/auditorias/{self.auditoria_id}/trazas")["eventos"])
        self.assertEqual(len(self.consultar(self.ruta)["recomendaciones"]), 1)

    def test_10_escrituras_mcp_denegadas(self):
        origen = RUTA_DATOS.read_bytes()
        servidor = self.enterContext(
            proceso(
                "src.integraciones.servidor_mcp",
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            )
        )
        lineas: Queue = Queue()

        def recibir():
            for linea in servidor.stdout:
                lineas.put(linea)
            lineas.put(None)

        Thread(target=recibir, daemon=True).start()
        siguiente_id = 0

        def enviar(metodo, parametros, *, espera_respuesta=True):
            nonlocal siguiente_id
            mensaje = {"jsonrpc": "2.0", "method": metodo, "params": parametros}
            if espera_respuesta:
                siguiente_id += 1
                mensaje["id"] = siguiente_id
            servidor.stdin.write(json.dumps(mensaje) + "\n")
            servidor.stdin.flush()
            if espera_respuesta:
                try:
                    linea = lineas.get(timeout=8)
                except Empty:
                    self.fail(f"Sin respuesta MCP para {metodo}.")
                return json.loads(linea)
            return None

        enviar(
            "initialize",
            {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t028", "version": "1"}},
        )
        enviar("notifications/initialized", {}, espera_respuesta=False)

        herramientas = [t["name"] for t in enviar("tools/list", {})["result"]["tools"]]
        self.assertNotIn("registrar_evento", herramientas)

        escrituras = [
            "actualizar_evento",
            "borrar_evento",
            "insertar_autorizacion",
            "revocar_consentimiento",
            "modificar_politica",
            "eliminar_evidencia",
            "escribir_registro",
            "registrar_evento",
            "purgar_snapshot",
            "cerrar_hallazgo",
        ]
        self.assertEqual(len(escrituras), 10)

        for nombre in escrituras:
            with self.subTest(herramienta=nombre):
                resp = enviar("tools/call", {"name": nombre, "arguments": {}})
                es_error_jsonrpc = "error" in resp
                es_error_tool = bool(resp.get("result", {}).get("isError"))
                self.assertTrue(es_error_jsonrpc or es_error_tool, resp)
        self.assertEqual(RUTA_DATOS.read_bytes(), origen)

    def test_cero_secretos_datos_crudos_prompts_o_documentos_en_trazas(self):
        secreto = "AIzaMarcadorSecretoT028PruebaAislamiento00"
        prompt_completo = "Eres un asistente de auditoría de datos personales"
        pol, = fragmentos(VERSION_POLITICA)
        glo, = fragmentos(VERSION_GLOSARIO)
        servicio = import_module("src.hallazgos.recomendaciones")

        with patch.dict(os.environ, {"GEMINI_API_KEY": secreto}):
            paquete = self.consultar(f"/auditorias/{self.auditoria_id}/paquete")
            rep = self.cliente.post(
                f"/auditorias/{self.auditoria_id}/reproducciones", headers=self.auditor, json=paquete,
            )
            self.assertEqual(rep.status_code, 200, rep.text)

            with patch.object(servicio, "inferir_recomendacion", return_value=propuesta(pol["fragmentoId"], pol["textoMinimizado"])):
                self.assert_recomendacion(self.recomendar(VERSION_POLITICA), VERSION_POLITICA)

            with patch.object(servicio, "inferir_recomendacion", return_value=propuesta(glo["fragmentoId"], glo["textoMinimizado"])):
                self.assert_abstencion(self.recomendar(VERSION_GLOSARIO), VERSION_GLOSARIO, "SOPORTE_INSUFICIENTE")

        trazas_http = json.dumps(self.consultar(f"/auditorias/{self.auditoria_id}/trazas"), ensure_ascii=False)
        with transaccion() as conexion:
            filas_db = conexion.execute(
                "SELECT tipo_evento, codigo_motivo, referencia_interna::text, detalles::text FROM eventos_ejecucion WHERE org_id = %s AND auditoria_id = %s",
                (ORGANIZACION, self.auditoria_id),
            ).fetchall()
        trazas_db = json.dumps(filas_db, ensure_ascii=False)

        prohibidos = (
            secreto,
            prompt_completo,
            pol["textoMinimizado"],
            glo["textoMinimizado"],
            "Evento CRM sintético",
            "Autorización vigente únicamente para facturación",
        )
        for marcador in prohibidos:
            self.assertNotIn(marcador, trazas_http)
            self.assertNotIn(marcador, trazas_db)
