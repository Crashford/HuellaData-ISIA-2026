from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
from urllib.error import HTTPError

from apoyo_p3 import PruebaRecomendacion, VERSION_GLOSARIO, VERSION_POLITICA, fragmentos, propuesta
from src.cumplimiento.corpus import publicar_corpus


class ContratoRecomendacionesTests(PruebaRecomendacion):
    def test_201_para_hallazgo_pendiente(self):
        self.assertEqual(self.hallazgo["estado"], "PENDIENTE")
        recuperar, inferir = self.dobles()
        self.assert_recomendacion(self.recomendar(), VERSION_POLITICA)
        recuperar.assert_called_once()
        inferir.assert_called_once()
        self.comprobar_auditoria_intacta()

    def test_201_para_hallazgo_en_revision(self):
        self.revisar("REVISAR")
        antes = self.consultar("/hallazgos", auditoriaId=self.auditoria_id)["hallazgos"]
        recuperar, inferir = self.dobles()
        self.assert_recomendacion(self.recomendar(), VERSION_POLITICA)
        recuperar.assert_called_once()
        inferir.assert_called_once()
        despues = self.consultar("/hallazgos", auditoriaId=self.auditoria_id)["hallazgos"]
        self.assertEqual(despues, antes)
        hallazgo, = despues
        self.assertEqual(hallazgo["estado"], "EN_REVISION")
        self.assertEqual(len(hallazgo["revisiones"]), 1)
        self.comprobar_auditoria_intacta()

    def test_corpus_ajeno_o_ausente_se_rechaza_antes_de_inferir(self):
        politica, = fragmentos(VERSION_POLITICA)
        ajeno = publicar_corpus("ORG-AJENA", "CORPUS-SD05", "1", [politica])
        with patch(
            "src.hallazgos.recomendaciones.inferir_recomendacion",
            return_value=propuesta(politica["fragmentoId"], politica["textoMinimizado"]),
        ) as inferir:
            for version in (ajeno, "CORPUS-SD05@2"):
                with self.subTest(version=version):
                    respuesta = self.recomendar(version)
                    self.assertEqual(respuesta.status_code, 422, respuesta.text)
                    self.assertEqual(respuesta.json()["codigo"], "CORPUS_NO_DISPONIBLE")
                    inferir.assert_not_called()
            self.assert_recomendacion(self.recomendar(), VERSION_POLITICA)
            inferir.assert_called_once()

    def test_409_para_hallazgo_cerrado_sin_invocaciones(self):
        self.revisar("CERRAR")
        recuperar, inferir = self.dobles()
        respuesta = self.recomendar()
        self.assertEqual(respuesta.status_code, 409, respuesta.text)
        self.assertEqual(respuesta.json()["codigo"], "HALLAZGO_CERRADO")
        recuperar.assert_not_called()
        inferir.assert_not_called()

    def test_409_si_el_cierre_gana_durante_la_inferencia(self):
        recuperar, inferir = self.dobles()
        iniciada, continuar = Event(), Event()

        def inferencia_pausada(*args, **kwargs):
            iniciada.set()
            if not continuar.wait(timeout=10):
                raise AssertionError("El cierre no liberó la inferencia sintética.")
            return inferir.return_value

        inferir.side_effect = inferencia_pausada
        with ThreadPoolExecutor(max_workers=1) as pool:
            peticion = pool.submit(self.recomendar)
            try:
                if not iniciada.wait(timeout=5):
                    respuesta = peticion.result(timeout=5)
                    self.fail(f"La solicitud no alcanzó el modelo. HTTP {respuesta.status_code}.")
                self.revisar("CERRAR")
            finally:
                continuar.set()
            respuesta = peticion.result(timeout=10)
        self.assertEqual(respuesta.status_code, 409, respuesta.text)
        self.assertEqual(respuesta.json()["codigo"], "HALLAZGO_CERRADO")
        recuperar.assert_called_once()
        inferir.assert_called_once()
        self.assertEqual(self.consultar(self.ruta)["recomendaciones"], [])
        hallazgo, = self.consultar("/hallazgos", auditoriaId=self.auditoria_id)["hallazgos"]
        self.assertEqual(hallazgo["estado"], "CERRADO")
        revision, = hallazgo["revisiones"]
        self.assertEqual(revision["decision"], "CERRAR")
        self.comprobar_auditoria_intacta()

    def test_historial_paginado_de_recomendacion_y_abstencion_despues_del_cierre(self):
        recuperar, inferir = self.dobles()
        recomendada = self.assert_recomendacion(self.recomendar(), VERSION_POLITICA)
        recuperar_glosario, inferir_glosario = self.dobles(VERSION_GLOSARIO)
        abstencion = self.assert_abstencion(
            self.recomendar(VERSION_GLOSARIO), VERSION_GLOSARIO, "SOPORTE_INSUFICIENTE",
        )
        antes = self.consultar(self.ruta)["recomendaciones"]
        self.assertCountEqual(
            [(r["ejecucionP3Id"], r["estado"]) for r in antes],
            [(recomendada["ejecucionP3Id"], "RECOMENDADA"), (abstencion["ejecucionP3Id"], "ABSTENCION")],
        )
        self.revisar("CERRAR")
        primera = self.consultar(self.ruta, limite=1)
        segunda = self.consultar(self.ruta, limite=1, cursor=primera["siguienteCursor"])
        self.assertEqual(primera["recomendaciones"] + segunda["recomendaciones"], antes)
        self.assertIsNone(segunda["siguienteCursor"])
        for doble in (recuperar, inferir, recuperar_glosario, inferir_glosario):
            doble.assert_called_once()
        self.comprobar_auditoria_intacta()

    def test_503_por_fallo_de_inferencia_sin_publicar_abstencion(self):
        recuperar, inferir = self.dobles()
        inferir.side_effect = HTTPError("https://proveedor-sintetico.invalid", 503, "Servicio indisponible", {}, None)
        respuesta = self.recomendar()
        self.assertEqual(respuesta.status_code, 503, respuesta.text)
        self.assertEqual(respuesta.json()["codigo"], "GENERACION_NO_DISPONIBLE")
        self.assertNotIn("proveedor-sintetico", respuesta.text)
        recuperar.assert_called_once()
        inferir.assert_called_once()
        self.assertEqual(self.consultar(self.ruta)["recomendaciones"], [])
        trazas = self.consultar(f"/auditorias/{self.auditoria_id}/trazas", etapa="P3")["eventos"]
        error, = [evento for evento in trazas if evento["tipo_evento"] == "GENAI_RESULTADO"]
        self.assertEqual((error["estado"], error["codigo_motivo"]), ("ERROR", "GENERACION_NO_DISPONIBLE"))
        self.assertNotIn("proveedor-sintetico", str(trazas))
        self.assertNotIn("Servicio indisponible", str(trazas))
        self.comprobar_auditoria_intacta()
