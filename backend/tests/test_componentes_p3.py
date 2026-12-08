"""Pruebas unitarias y de integración de componentes P3: RAG (T023), Gemini (T024) y trazas (T025)."""

from io import BytesIO
import json
import os
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from apoyo_p3 import PruebaRecomendacion, VERSION_GLOSARIO, VERSION_POLITICA

from src.cumplimiento.recuperacion import recuperar_fragmentos
from src.hallazgos.gemini import ErrorGeneracion, inferir_recomendacion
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


class RagYTrazasP3Tests(PruebaRecomendacion):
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
