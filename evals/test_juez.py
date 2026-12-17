import copy
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from acuerdo_juez import calcular, leer_modelos, manifiesto, resolver_humanos
from juez import ErrorJuez, gemini, leer_rubrica, validar_respuesta, veredicto


RUBRICA = leer_rubrica()
PRUEBAS = "patch_pruebas"
FUENTES = {"artefacto.patch": ["+self.assertEqual(actual, esperado)"]}
RESPUESTA = {"criterios": {k: {"puntaje": 2, "justificacion": "Compara valores.", "anclas": ["P0001"]}
                            for k in ("LEG", "BOR", "ASE")}}


class ValidacionJuezTests(unittest.TestCase):
    def validar(self, respuesta):
        return validar_respuesta(json.dumps(respuesta), RUBRICA, PRUEBAS, FUENTES)

    def test_puntajes_validos_y_na_local(self):
        cal, _, _, ase = self.validar(RESPUESTA)
        self.assertIsNone(cal["puntaje"])
        self.assertEqual(ase["evidencia"][0], {"ancla": "P0001", "ruta": "artefacto.patch", "linea": 1,
                                              "cita": "+self.assertEqual(actual, esperado)"})

    def test_cuando_falta_un_criterio_o_su_evidencia(self):
        for alteracion in ({"criterios": {}}, {"criterios": {**RESPUESTA["criterios"], "ASE": {**RESPUESTA["criterios"]["ASE"], "anclas": []}}}):
            with self.subTest(alteracion=alteracion), self.assertRaises(ErrorJuez) as error:
                self.validar(alteracion)
            self.assertEqual(error.exception.estado, "respuesta_incompleta")

    def test_rechaza_entradas_fuera_del_contrato(self):
        for cambios in ({"puntaje": True}, {"puntaje": 4}, {"anclas": ["P0042"]}):
            respuesta = copy.deepcopy(RESPUESTA)
            respuesta["criterios"]["ASE"].update(cambios)
            with self.subTest(cambios=cambios), self.assertRaises(ErrorJuez) as error:
                self.validar(respuesta)
            self.assertEqual(error.exception.estado, "respuesta_invalida")
        for bruto in ("```json {} ```", '{"criterios": {}, "criterios": {}}'):
            with self.assertRaises(ErrorJuez):
                validar_respuesta(bruto, RUBRICA, PRUEBAS, FUENTES)

    def test_no_se_puntua_un_criterio_no_aplicable(self):
        respuesta = copy.deepcopy(RESPUESTA)
        respuesta["criterios"]["CAL"] = respuesta["criterios"]["ASE"]
        with self.assertRaises(ErrorJuez):
            self.validar(respuesta)

    def test_una_asercion_irrelevante_no_se_compensa_con_legibilidad(self):
        self.assertEqual(veredicto(RUBRICA, {"CAL": None, "LEG": 3, "BOR": 3, "ASE": 0}), "rechazado")

    def test_error_http_no_registra_cuerpo_ni_clave(self):
        clave = "secreto-de-prueba"
        with patch("juez.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError("https://example.invalid", 429, clave, None, None)
            with self.assertRaises(ErrorJuez) as error:
                gemini("gemini-sintetico", clave, {"contents": []})
        self.assertEqual((error.exception.estado, str(error.exception)), ("llamada_fallida", "HTTP 429 del proveedor"))


class AcuerdoTests(unittest.TestCase):
    def setUp(self):
        self.muestras = {f["muestra"]: f for f, _ in manifiesto(RUBRICA)}
        self.puntajes = {"CAL": None, "LEG": 2, "BOR": 2, "ASE": 2}
        self.humana = {"revisor": "SIMULACION UNITARIA", "fecha": "2026-12-16T00:00:00Z", "estado": "real",
                      "tipo_revision": "individual", "resolucion": "", "puntajes": self.puntajes}

    def test_una_simulacion_del_modelo_no_entra_al_acuerdo(self):
        with TemporaryDirectory() as directorio:
            ruta = Path(directorio) / "simulacion.json"
            ruta.write_text(json.dumps({"modo": "simulado", "estado": "evaluado", "llamada_intentada": True}), encoding="utf-8")
            self.assertEqual(leer_modelos([ruta], self.muestras, RUBRICA), {})
        r = calcular({"m01": [self.humana]}, {}, self.muestras, RUBRICA)
        self.assertEqual((r["estado"], r["pares_evaluables"], r["veredicto"]["proporcion"]), ("pendiente", 0, None))

    def test_formula_con_datos_unitarios_y_exclusion_na(self):
        modelo = {"puntajes": {**self.puntajes, "BOR": 3}, "veredicto": "aprobado"}
        r = calcular({"m01": [self.humana]}, {"m01": modelo}, self.muestras, RUBRICA)
        self.assertEqual(r["veredicto"], {"coinciden": 1, "denominador": 1, "proporcion": 1.0})
        self.assertEqual(r["criterios"]["BOR"]["coinciden"], 0)
        self.assertEqual(r["criterios"]["CAL"]["denominador"], 0)
        self.assertEqual(r["criterios"]["CAL"]["no_aplica_ambos"], 1)

    def test_desacuerdo_necesita_consenso_documentado(self):
        otra = {**self.humana, "revisor": "SIMULACION UNITARIA 2", "puntajes": {**self.puntajes, "ASE": 1}}
        consenso = {**self.humana, "tipo_revision": "consenso", "resolucion": "Caso unitario de arbitraje."}
        self.assertEqual(resolver_humanos([self.humana, otra]), (None, "desacuerdo_humano_pendiente"))
        self.assertEqual(resolver_humanos([self.humana, otra, consenso]), (self.puntajes, "consenso_documentado"))
