"""Auditoría P1 y dobles de las fronteras propuestas para P3."""

from copy import deepcopy
from importlib import import_module
import json
from pathlib import Path
from unittest.mock import Mock, patch

from apoyo_p1 import PruebaAuditoriaP1

CORPUS = json.loads((Path(__file__).parent / "fixtures" / "corpus_p3.json").read_text(encoding="utf-8"))
VERSION_POLITICA = "CORPUS-SIM@1"
VERSION_GLOSARIO = "CORPUS-SIM@2"
ACCION = "VERIFICAR_AUTORIZACION_PUBLICIDAD"
CAMPOS_FRAGMENTO = ("documentoId", "versionDocumento", "fragmentoId", "localizador", "textoMinimizado", "hash")


def fragmentos(version):
    return deepcopy(next(v["fragmentos"] for v in CORPUS["versiones"] if v["corpusVersion"] == version))


def propuesta(fragmento_id, extracto):
    return {
        "modeloId": "gemini-sintetico",
        "modeloVersion": "gemini-sintetico-1",
        "estado": "RECOMENDADA",
        "afirmaciones": [{"codigoAccion": ACCION, "citas": [{"fragmentoId": fragmento_id, "extracto": extracto}]}],
    }


class PruebaRecomendacion(PruebaAuditoriaP1):
    def setUp(self):
        super().setUp()
        self.auditoria_id, self.auditoria = self.ejecutar_auditoria()
        self.evaluacion = next(
            fila for fila in self.auditoria["evaluaciones"]
            if fila["eventoId"] == CORPUS["contexto"]["eventoId"] and fila["idRN"] == CORPUS["contexto"]["idRN"]
        )
        self.hallazgo, = self.esperar(
            lambda: self.consultar("/hallazgos", auditoriaId=self.auditoria_id)["hallazgos"], bool,
        )
        self.ruta_hallazgo = f"/hallazgos/{self.hallazgo['hallazgoId']}"
        self.ruta = f"{self.ruta_hallazgo}/recomendaciones"
        self.assertEqual(self.hallazgo["evaluacionId"], self.evaluacion["evaluacionId"])

    def revisar(self, decision):
        respuesta = self.cliente.post(
            f"{self.ruta_hallazgo}/revisiones", headers=self.auditor,
            json={
                "versionEsperada": self.hallazgo["version"],
                "decision": decision,
                "motivo": "Revisión sintética de la finalidad y de su evidencia.",
                "evidenciaIds": self.evaluacion["evidenciaIds"],
            },
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        self.hallazgo["version"] = respuesta.json()["version"]

    def recomendar(self, version=VERSION_POLITICA):
        return self.cliente.post(self.ruta, headers=self.auditor, json={"corpusVersion": version})

    def comprobar_auditoria_intacta(self):
        self.assertEqual(self.consultar(f"/auditorias/{self.auditoria_id}"), self.auditoria)

    def dobles(self, version=VERSION_POLITICA):
        """Propone sustituir solo las funciones de recuperación e inferencia del futuro servicio."""
        fragmento, = fragmentos(version)
        recuperar = Mock(return_value=[fragmento])
        # En el corpus de glosario se fuerza la misma recomendación con una cita literal.
        inferir = Mock(return_value=propuesta(fragmento["fragmentoId"], fragmento["textoMinimizado"]))
        try:
            servicio = import_module("src.hallazgos.recomendaciones")
        except ModuleNotFoundError as error:
            if error.name != "src.hallazgos.recomendaciones":
                raise
        else:
            self.enterContext(patch.object(servicio, "recuperar_fragmentos", recuperar))
            self.enterContext(patch.object(servicio, "inferir_recomendacion", inferir))
        return recuperar, inferir

    def assert_recomendacion(self, respuesta, version):
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        salida = respuesta.json()
        self.assertEqual(salida["corpusVersion"], version)
        self.assertTrue(salida["ejecucionP3Id"])
        self.assertEqual(salida["modeloId"], "gemini-sintetico")
        self.assertEqual(salida["modeloVersion"], "gemini-sintetico-1")
        self.assertEqual(salida["estado"], "RECOMENDADA")
        esperados = [{k: f[k] for k in CAMPOS_FRAGMENTO} for f in fragmentos(version)]
        recuperados = salida["fragmentosRecuperados"]
        self.assertEqual([{k: f[k] for k in CAMPOS_FRAGMENTO} for f in recuperados], esperados)
        afirmacion, = salida["afirmaciones"]
        self.assertEqual(afirmacion["codigoAccion"], ACCION)
        self.assertEqual(afirmacion["texto"], CORPUS["catalogoAcciones"][0]["texto"])
        cita, = afirmacion["citas"]
        self.assertEqual(cita["fragmentoId"], esperados[0]["fragmentoId"])
        self.assertTrue(cita["extracto"])
        self.assertIn(cita["extracto"], esperados[0]["textoMinimizado"])
        return salida

    def assert_abstencion(self, respuesta, version, motivo):
        self.assertEqual(respuesta.status_code, 201, respuesta.text)
        salida = respuesta.json()
        self.assertEqual(salida["corpusVersion"], version)
        self.assertEqual((salida["estado"], salida["motivoCodigo"]), ("ABSTENCION", motivo))
        self.assertEqual(salida["afirmaciones"], [])
        self.assertEqual(
            [f["fragmentoId"] for f in salida["fragmentosRecuperados"]],
            [f["fragmentoId"] for f in fragmentos(version)],
        )
        return salida
