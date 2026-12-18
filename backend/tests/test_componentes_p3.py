"""Pruebas unitarias y de integración de componentes P3: RAG (T023), Gemini (T024) y trazas (T025)."""

from io import BytesIO
import json
import os
import subprocess
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from apoyo_p1 import ORGANIZACION, RUTA_DATOS
from apoyo_p3 import PruebaRecomendacion, VERSION_GLOSARIO, VERSION_POLITICA

from src.cumplimiento.recuperacion import recuperar_fragmentos
from src.hallazgos.gemini import ErrorGeneracion, inferir_recomendacion
from src.integraciones.cliente_mcp import abrir_mcp
from src.persistencia import transaccion
from src.seguridad import ErrorAcceso


class _RespuestaFalsa:
    def __init__(self, payload: dict):
        self._datos = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._datos

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class AdaptadorGeminiTests(TestCase):
    def setUp(self):
        self.contexto = {"idRN": "RN-02", "finalidad": "PUBLICIDAD", "motivoCodigo": "AUTORIZACION_NO_APLICABLE"}
        self.fragmentos = [{
            "fragmentoId": "POL-SIM-01@1#publicidad",
            "textoMinimizado": "Antes de decidir la acción correctiva por un envío publicitario, compruebe que exista una autorización vigente para publicidad.",
        }]
        self.catalogo = {"VERIFICAR_AUTORIZACION_PUBLICIDAD": "Verificar autorización publicitaria."}

    def test_error_sin_clave_o_modelo(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GEMINI_MODEL": "gemini-3.5-flash-lite"}):
            with self.assertRaises(ErrorGeneracion) as ctx:
                inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
            self.assertEqual(ctx.exception.codigo, "PROVEEDOR_NO_CONFIGURADO")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "clave-ficticia", "GEMINI_MODEL": ""}):
            with self.assertRaises(ErrorGeneracion) as ctx:
                inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
            self.assertEqual(ctx.exception.codigo, "MODELO_NO_CONFIGURADO")

    def test_error_http_y_timeout_clasificados_sin_exponer_secretos(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSecretoFicticio123456789012345678901", "GEMINI_MODEL": "gemini-3.5-flash-lite"}):
            with patch("src.hallazgos.gemini.urlopen", side_effect=HTTPError("https://api.invalid", 503, "Unavailable", {}, BytesIO(b"{}"))):
                with self.assertRaises(ErrorGeneracion) as ctx:
                    inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
                self.assertEqual(ctx.exception.codigo, "ERROR_PROVEEDOR")
                self.assertNotIn("AIzaSecretoFicticio", ctx.exception.mensaje)

            with patch("src.hallazgos.gemini.urlopen", side_effect=TimeoutError("timed out")):
                with self.assertRaises(ErrorGeneracion) as ctx:
                    inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
                self.assertEqual(ctx.exception.codigo, "TIMEOUT_PROVEEDOR")

            with patch("src.hallazgos.gemini.urlopen", side_effect=URLError("dns")):
                with self.assertRaises(ErrorGeneracion) as ctx:
                    inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
                self.assertEqual(ctx.exception.codigo, "ERROR_CONEXION")

    def test_parseo_de_salida_estructurada(self):
        respuesta_api = {
            "modelVersion": "gemini-3.5-flash-lite",
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "estado": "RECOMENDADA",
                            "afirmaciones": [{
                                "codigoAccion": "VERIFICAR_AUTORIZACION_PUBLICIDAD",
                                "citas": [{
                                    "fragmentoId": "POL-SIM-01@1#publicidad",
                                    "extracto": "compruebe que exista una autorización vigente para publicidad.",
                                }],
                            }],
                            "motivoCodigo": "",
                        }),
                    }],
                },
            }],
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "clave-ficticia", "GEMINI_MODEL": "gemini-3.5-flash-lite"}):
            with patch("src.hallazgos.gemini.urlopen", return_value=_RespuestaFalsa(respuesta_api)):
                salida = inferir_recomendacion(self.contexto, self.fragmentos, self.catalogo)
        self.assertEqual(salida["modeloId"], "gemini-3.5-flash-lite")
        self.assertEqual(salida["modeloVersion"], "gemini-3.5-flash-lite")
        self.assertEqual(salida["estado"], "RECOMENDADA")
        self.assertEqual(len(salida["afirmaciones"]), 1)

    def test_sd12_cuerpo_proveedor_proyecta_solo_contexto_autorizado(self):
        contexto = {
            **self.contexto,
            "eventoId": "evento-interno-sd12",
            "auditoriaId": "auditoria-interna-sd12",
            "orgId": "org-interna-sd12",
        }
        fragmento = {**self.fragmentos[0], "hash": "huella-interna-sd12", "documentoId": "doc-interno-sd12"}
        clave = "marcador-ficticio-sd12"
        with patch.dict(os.environ, {"GEMINI_API_KEY": clave, "GEMINI_MODEL": "gemini-sintetico"}):
            with patch("src.hallazgos.gemini.urlopen", side_effect=TimeoutError) as transporte:
                with self.assertRaises(ErrorGeneracion):
                    inferir_recomendacion(contexto, [fragmento], self.catalogo)
        transporte.assert_called_once()
        peticion, = transporte.call_args.args
        cuerpo = json.loads(peticion.data)
        self.assertEqual(set(cuerpo), {"contents", "generationConfig"})
        contenido, = cuerpo["contents"]
        parte, = contenido["parts"]
        self.assertEqual(set(parte), {"text"})
        prompt = parte["text"]
        self.assertIn("regla=RN-02, finalidad=PUBLICIDAD, motivo=AUTORIZACION_NO_APLICABLE.", prompt)
        self.assertIn(f"[{fragmento['fragmentoId']}] {fragmento['textoMinimizado']}", prompt)
        self.assertIn("VERIFICAR_AUTORIZACION_PUBLICIDAD: Verificar autorización publicitaria.", prompt)
        for valor in (
            contexto["eventoId"], contexto["auditoriaId"], contexto["orgId"],
            fragmento["hash"], fragmento["documentoId"], clave,
        ):
            self.assertNotIn(valor, peticion.data.decode("utf-8"))
        self.assertTrue(any(k.lower() == "x-goog-api-key" and v == clave for k, v in peticion.header_items()))

    def test_sd14_subproceso_mcp_no_hereda_clave_del_proveedor(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "marcador-ficticio-sd14"}):
            with patch("src.integraciones.cliente_mcp.subprocess.Popen", wraps=subprocess.Popen) as lanzar:
                with abrir_mcp(ORGANIZACION, RUTA_DATOS) as cliente:
                    self.assertCountEqual(cliente.listar_herramientas(), ["listar_eventos", "consultar_historial", "leer_documento"])
        lanzar.assert_called_once()
        self.assertNotIn("GEMINI_API_KEY", lanzar.call_args.kwargs["env"])


class RagYTrazasP3Tests(PruebaRecomendacion):
    def test_sd01_motivos_de_abstencion_en_api_persistencia_y_trazas(self):
        casos = (
            ("soporte", {"motivoCodigo": "SOPORTE_INSUFICIENTE"}, "SOPORTE_INSUFICIENTE"),
            ("citas", {"motivoCodigo": "CITAS_INVALIDAS"}, "CITAS_INVALIDAS"),
            ("ausente", {}, "SOPORTE_INSUFICIENTE"),
            ("fuera_del_catalogo", {"motivoCodigo": "MARCADOR-SINTETICO-SD-01"}, "SOPORTE_INSUFICIENTE"),
            ("tipo_inesperado", {"motivoCodigo": ["MARCADOR-SINTETICO-SD-01"]}, "SOPORTE_INSUFICIENTE"),
        )
        for caso, campos, esperado in casos:
            with self.subTest(caso=caso):
                salida_modelo = {"estado": "ABSTENCION", "afirmaciones": [], **campos}
                respuesta_falsa = _RespuestaFalsa({
                    "candidates": [{"content": {"parts": [{"text": json.dumps(salida_modelo)}]}}],
                })
                with patch.dict(os.environ, {"GEMINI_API_KEY": "clave-ficticia", "GEMINI_MODEL": "gemini-sintetico"}):
                    with patch("src.hallazgos.gemini.urlopen", return_value=respuesta_falsa) as proveedor:
                        salida = self.assert_abstencion(self.recomendar(VERSION_GLOSARIO), VERSION_GLOSARIO, esperado)
                        proveedor.assert_called_once()

                ejecucion_id = salida["ejecucionP3Id"]
                historial = self.consultar(self.ruta)["recomendaciones"]
                self.assertEqual(next(r for r in historial if r["ejecucionP3Id"] == ejecucion_id), salida)
                with transaccion() as conexion:
                    guardada = conexion.execute(
                        """SELECT estado, motivo_codigo, afirmaciones FROM recomendaciones_hallazgo
                           WHERE org_id = %s AND ejecucion_p3_id = %s""",
                        ("ORG-SIM", ejecucion_id),
                    ).fetchone()
                    trazas_db = conexion.execute(
                        """SELECT tipo_evento, estado, codigo_motivo FROM eventos_ejecucion
                           WHERE org_id = %s AND auditoria_id = %s AND ejecucion_id = %s AND etapa = 'P3'
                           ORDER BY secuencia""",
                        ("ORG-SIM", self.auditoria_id, ejecucion_id),
                    ).fetchall()
                self.assertEqual(guardada, ("ABSTENCION", esperado, []))
                trazas = self.consultar(f"/auditorias/{self.auditoria_id}/trazas", etapa="P3")["eventos"]
                tipos = [("RAG_RESULTADO", "OK", None), ("GENAI_RESULTADO", "ABSTENCION", esperado)]
                if esperado == "SOPORTE_INSUFICIENTE":
                    tipos.append(("ABSTENCION_EVIDENCIA_INSUFICIENTE", "ABSTENCION", esperado))
                self.assertEqual(trazas_db, tipos)
                self.assertEqual(
                    [(t["tipo_evento"], t["estado"], t["codigo_motivo"]) for t in trazas if t["ejecucion_id"] == ejecucion_id],
                    tipos,
                )

    def test_recuperacion_real_desde_postgresql_y_aislamiento_por_organizacion(self):
        politica = recuperar_fragmentos(
            "ORG-SIM", VERSION_POLITICA,
            id_rn="RN-02", finalidad="PUBLICIDAD", motivo_codigo="AUTORIZACION_NO_APLICABLE",
        )
        self.assertEqual([f["fragmentoId"] for f in politica], ["POL-SIM-01@1#publicidad"])

        glosario = recuperar_fragmentos(
            "ORG-SIM", VERSION_GLOSARIO,
            id_rn="RN-02", finalidad="PUBLICIDAD", motivo_codigo="AUTORIZACION_NO_APLICABLE",
        )
        self.assertEqual([f["fragmentoId"] for f in glosario], ["GLO-SIM-01@1#publicidad"])

        with self.assertRaises(ErrorAcceso) as ctx:
            recuperar_fragmentos(
                "OTRA-ORG", VERSION_POLITICA,
                id_rn="RN-02", finalidad="PUBLICIDAD", motivo_codigo="AUTORIZACION_NO_APLICABLE",
            )
        self.assertEqual((ctx.exception.estado, ctx.exception.codigo), (422, "CORPUS_NO_DISPONIBLE"))

    def test_trazas_p3_incluyen_rag_genai_y_observacion_de_abstencion(self):
        # Usa recuperación real de PostgreSQL (solo simula inferencia) para verificar ambos flujos y trazas.
        from importlib import import_module
        from apoyo_p3 import fragmentos, propuesta

        servicio = import_module("src.hallazgos.recomendaciones")
        pol, = fragmentos(VERSION_POLITICA)
        glo, = fragmentos(VERSION_GLOSARIO)

        with patch.object(servicio, "inferir_recomendacion", return_value=propuesta(pol["fragmentoId"], pol["textoMinimizado"])):
            rec = self.assert_recomendacion(self.recomendar(VERSION_POLITICA), VERSION_POLITICA)

        with patch.object(servicio, "inferir_recomendacion", return_value=propuesta(glo["fragmentoId"], glo["textoMinimizado"])):
            abs_out = self.assert_abstencion(self.recomendar(VERSION_GLOSARIO), VERSION_GLOSARIO, "SOPORTE_INSUFICIENTE")

        trazas_p3 = self.consultar(f"/auditorias/{self.auditoria_id}/trazas", etapa="P3")["eventos"]
        tipos = [(e["tipo_evento"], e["origen"], e["estado"]) for e in trazas_p3]
        self.assertEqual(tipos, [
            ("RAG_RESULTADO", "BACKEND", "OK"),
            ("GENAI_RESULTADO", "BACKEND", "RECOMENDADA"),
            ("RAG_RESULTADO", "BACKEND", "OK"),
            ("GENAI_RESULTADO", "BACKEND", "ABSTENCION"),
            ("ABSTENCION_EVIDENCIA_INSUFICIENTE", "AGENTE", "ABSTENCION"),
        ])
        self.assertEqual(trazas_p3[1]["referencia_interna"], {"tipo": "RECOMENDACION", "id": rec["ejecucionP3Id"]})
        self.assertEqual(trazas_p3[4]["referencia_interna"], {"tipo": "RECOMENDACION", "id": abs_out["ejecucionP3Id"]})
        self.assertEqual(trazas_p3[4]["codigo_motivo"], "SOPORTE_INSUFICIENTE")
