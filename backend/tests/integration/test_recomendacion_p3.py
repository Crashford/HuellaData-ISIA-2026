from hashlib import sha256
from unittest import TestCase

from apoyo_p3 import ACCION, CORPUS, PruebaRecomendacion, VERSION_GLOSARIO, VERSION_POLITICA, fragmentos, propuesta


class CorpusSinteticoP3Tests(TestCase):
    def test_huellas_de_los_fragmentos_y_alcance_de_la_pauta(self):
        politica, = fragmentos(VERSION_POLITICA)
        glosario, = fragmentos(VERSION_GLOSARIO)
        self.assertEqual(len({politica["fragmentoId"], glosario["fragmentoId"]}), 2)
        self.assertEqual({v["orgId"] for v in CORPUS["versiones"]}, {"ORG-SIM"})
        for fragmento in (politica, glosario):
            self.assertEqual(fragmento["hash"], sha256(fragmento["textoMinimizado"].encode("utf-8")).hexdigest())
            self.assertIn("publicidad", fragmento["textoMinimizado"].lower())
        self.assertEqual(politica["tipo"], "POLITICA")
        self.assertEqual(politica["aplicabilidad"], [{"idRN": "RN-02", "finalidad": "PUBLICIDAD", "codigoAccion": ACCION}])
        self.assertEqual(glosario["tipo"], "GLOSARIO")
        self.assertEqual(glosario["aplicabilidad"], [])
        self.assertEqual([accion["codigoAccion"] for accion in CORPUS["catalogoAcciones"]], [ACCION])


class AceptacionCitasP3Tests(PruebaRecomendacion):
    def test_glosario_literal_no_sustenta_una_accion(self):
        recuperar, inferir = self.dobles(VERSION_GLOSARIO)
        glosario, = fragmentos(VERSION_GLOSARIO)
        cita, = inferir.return_value["afirmaciones"][0]["citas"]
        self.assertEqual(cita["fragmentoId"], glosario["fragmentoId"])
        self.assertIn(cita["extracto"], glosario["textoMinimizado"])
        self.assert_abstencion(self.recomendar(VERSION_GLOSARIO), VERSION_GLOSARIO, "SOPORTE_INSUFICIENTE")
        recuperar.assert_called_once()
        inferir.assert_called_once()
        self.comprobar_auditoria_intacta()

    def test_cita_ajena_al_corpus_o_extracto_alterado(self):
        _, inferir = self.dobles()
        politica, = fragmentos(VERSION_POLITICA)
        glosario, = fragmentos(VERSION_GLOSARIO)
        sin_citas = propuesta(politica["fragmentoId"], politica["textoMinimizado"])
        sin_citas["afirmaciones"][0]["citas"] = []
        controles = (
            ("ausente", sin_citas),
            ("ajena", propuesta(glosario["fragmentoId"], glosario["textoMinimizado"])),
            ("alterada", propuesta(politica["fragmentoId"], "La autorización de facturación habilita la publicidad.")),
        )
        for caso, salida in controles:
            with self.subTest(caso=caso):
                inferir.reset_mock()
                inferir.return_value = salida
                self.assert_abstencion(self.recomendar(), VERSION_POLITICA, "CITAS_INVALIDAS")
                inferir.assert_called_once()
        self.comprobar_auditoria_intacta()
