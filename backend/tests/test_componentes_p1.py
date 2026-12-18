from dataclasses import replace
from datetime import datetime, timedelta
from unittest import TestCase

from apoyo import esquema_de_prueba
from apoyo_p1 import ORGANIZACION, RUTA_DATOS, SOLICITUD
from src.auditoria.motor import Estado, evaluar
from src.autorizaciones.historial import (
    DecisionAutorizacion, Revocacion, VersionAutorizacion, resolver_autorizacion,
)
from src.cumplimiento.politicas import Excepcion, catalogo_sintetico
from src.identidad.modelo import Identidad, VinculoOrigen, correlacionar
from src.integraciones.cliente_mcp import abrir_mcp
from src.integraciones.cobertura import AmbitoLectura, Cobertura, capturar_cobertura, cargar_cobertura, guardar_avance
from src.integraciones.modelo import EventoFuente, EventoTratamiento, RegistroDocumental
from src.persistencia import aplicar_migraciones

DESDE = datetime.fromisoformat(SOLICITUD["desde"])
HASTA = datetime.fromisoformat(SOLICITUD["hasta"])
INSTANTE = DESDE + timedelta(hours=9)
FACTURA = frozenset({"FACTURACION"})


def alcance(fuente, ambito, *, auditoria="auditoria-prueba", org=ORGANIZACION):
    return AmbitoLectura(org, auditoria, fuente, ambito, DESDE, HASTA)


class IdentidadYAutorizacionTests(TestCase):
    def test_identidad_ambigua_no_atribuye_evento_y_respeta_ambito(self):
        vinculos = (
            VinculoOrigen(ORGANIZACION, "crm", " t-SIM-001 ", "titular-A"),
            VinculoOrigen(ORGANIZACION, "crm", "T-SIM-001", "titular-B"),
            VinculoOrigen("ORG-AJENA", "crm", "T-SIM-001", "titular-ajeno"),
            VinculoOrigen(ORGANIZACION, "documental", "T-SIM-001", "titular-documental"),
        )
        identidad = correlacionar(ORGANIZACION, "crm", "T-SIM-001", vinculos)
        self.assertEqual(identidad, Identidad(None, "IDENTIDAD_AMBIGUA"))
        self.assertEqual(
            correlacionar(ORGANIZACION, "crm", "T-SIM-001", vinculos[:1] + vinculos[2:]),
            Identidad("titular-A"),
        )

    def test_autorizacion_posterior_y_fin_exclusivo(self):
        version = VersionAutorizacion("AUT-A", "A", 1, FACTURA, INSTANTE, HASTA, "evidencia")
        for instante, aplicable in (
            (INSTANTE - timedelta(microseconds=1), False), (INSTANTE, True), (HASTA, False),
        ):
            with self.subTest(instante=instante):
                decision = resolver_autorizacion("A", "FACTURACION", instante, (version,))
                self.assertEqual(decision.aplicable, aplicable)

    def test_revocacion_vigente_desde_el_instante_efectivo(self):
        version = VersionAutorizacion("AUT-A", "A", 1, FACTURA, DESDE, HASTA, "aut")
        revocacion = Revocacion("AUT-A", INSTANTE, FACTURA, "revocacion")
        antes = resolver_autorizacion("A", "FACTURACION", INSTANTE - timedelta(microseconds=1), (version,), (revocacion,))
        vigente = resolver_autorizacion("A", "FACTURACION", INSTANTE, (version,), (revocacion,))
        self.assertTrue(antes.aplicable)
        self.assertFalse(vigente.aplicable)
        self.assertIn("revocacion", vigente.evidencia_ids)

    def test_fecha_desconocida_no_se_rellena(self):
        version = VersionAutorizacion("AUT-A", "A", 1, FACTURA, None, HASTA, "aut")
        decision = resolver_autorizacion("A", "FACTURACION", INSTANTE, (version,))
        self.assertFalse(decision.aplicable)
        self.assertTrue(decision.indeterminada)
        self.assertIsNone(version.desde)


class IntegracionDeComponentesTests(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())
        aplicar_migraciones()

    def test_cliente_real_consulta_documentos_y_motor_usa_cobertura_de_c(self):
        crm = alcance("crm", "*")
        titulares = ("T-SIM-001", "T-SIM-002", "T-SIM-003")
        with abrir_mcp(ORGANIZACION, RUTA_DATOS) as cliente:
            self.assertCountEqual(cliente.listar_herramientas(), ["listar_eventos", "consultar_historial", "leer_documento"])
            origen = capturar_cobertura(cliente, crm, limite=2)
            documentos = [
                capturar_cobertura(cliente, alcance("documental", titular), limite=2)
                for titular in titulares
            ]
            vacia = capturar_cobertura(cliente, alcance("documental", "T-SIM-004"))
        self.assertEqual(origen.estado, "COMPLETA")
        self.assertEqual(origen.intentos, 2)
        self.assertEqual([c.estado for c in documentos], ["COMPLETA", "COMPLETA", "NO_DISPONIBLE"])
        self.assertEqual(vacia.estado, "COMPLETA")
        self.assertEqual(vacia.items, ())
        self.assertEqual(documentos[2].error_codigo, "FUENTE_NO_DISPONIBLE")
        self.assertEqual(cargar_cobertura(documentos[2].lectura), documentos[2])
        vinculos = tuple(VinculoOrigen(ORGANIZACION, "crm", titular, titular) for titular in titulares)
        resultados = {}
        for item in origen.items:
            evento = EventoTratamiento.desde_fuente(ORGANIZACION, EventoFuente.model_validate(item))
            identidad = correlacionar(ORGANIZACION, evento.fuente_id, evento.identificador_ficticio, vinculos)
            documental = next(c for c in documentos if c.lectura.ambito == identidad.titular_id)
            registros = [RegistroDocumental.model_validate(dato) for dato in documental.items]
            versiones = tuple(
                VersionAutorizacion(r.id, identidad.titular_id, 1, frozenset(r.finalidades),
                                     r.desde, r.hasta, r.evidencia.evidencia_id)
                for r in registros
            )
            autorizacion = resolver_autorizacion(identidad.titular_id, evento.finalidad, evento.instante, versiones)
            resultados[evento.evento_id] = evaluar(
                crm.auditoria_id, evento, identidad, autorizacion,
                (origen, *documentos), catalogo_sintetico(ORGANIZACION),
            )
        self.assertEqual({id: ev.estado for id, ev in resultados.items()}, {
            "EV-SIM-001": Estado.SIN_HALLAZGO, "EV-SIM-002": Estado.POSIBLE_INCONSISTENCIA,
            "EV-SIM-003": Estado.INDETERMINADO,
        })
        c = resultados["EV-SIM-003"]
        self.assertEqual(c.motivo, "COBERTURA_INCOMPLETA")
        self.assertCountEqual(c.cobertura_ids, [origen.cobertura_id, documentos[2].cobertura_id])
        for evento_id in ("EV-SIM-001", "EV-SIM-002"):
            self.assertNotIn(documentos[2].cobertura_id, resultados[evento_id].cobertura_ids)
            self.assertEqual(len(resultados[evento_id].evidencia_ids), 2)

    def test_una_sesion_mcp_no_puede_registrar_cobertura_en_otra_organizacion(self):
        ajena = alcance("crm", "*", org="ORG-AJENA")
        with abrir_mcp(ORGANIZACION, RUTA_DATOS) as cliente:
            with self.assertRaises(ValueError):
                capturar_cobertura(cliente, ajena)
        self.assertIsNone(cargar_cobertura(ajena))

    def test_pagina_y_cursor_sobreviven_error_y_reconexion(self):
        lectura = alcance("crm", "*")
        with abrir_mcp(ORGANIZACION, RUTA_DATOS) as cliente:
            pagina = cliente.listar_eventos(DESDE, HASTA, limite=1)
        items = tuple(item.model_dump(mode="json") for item in pagina.items)
        parcial = guardar_avance(lectura, None, items=items, siguiente=pagina.siguienteCursor)
        fallo = guardar_avance(lectura, parcial.cursor_confirmado, error="TIMEOUT")
        recuperada = cargar_cobertura(lectura)
        self.assertEqual(recuperada, fallo)
        self.assertEqual(recuperada.estado, "PARCIAL")
        self.assertEqual(recuperada.cursor_confirmado, parcial.cursor_confirmado)
        self.assertEqual(recuperada.items, parcial.items)
        with abrir_mcp(ORGANIZACION, RUTA_DATOS) as cliente:
            final = capturar_cobertura(cliente, lectura, limite=1)
        self.assertEqual(final.estado, "COMPLETA")
        self.assertEqual(len(final.items), 3)
        self.assertEqual({item["eventoId"] for item in final.items}, {"EV-SIM-001", "EV-SIM-002", "EV-SIM-003"})
        self.assertIsNone(final.error_codigo)


class PrecedenciaTests(TestCase):
    def setUp(self):
        self.politica = catalogo_sintetico(ORGANIZACION)[0]
        self.desconocida = DecisionAutorizacion(False, False, ())
        self.evento = EventoTratamiento(ORGANIZACION, "crm", "evento", "A", INSTANTE, "FACTURACION", "evento-ref")
        self.crm = Cobertura(alcance("crm", "*"), "COMPLETA")
        self.documental = Cobertura(alcance("documental", "A"), "COMPLETA")
        self.pendiente = Excepcion(FACTURA, DESDE, HASTA, "Motivo de prueba")
        self.aprobada = replace(self.pendiente, aprobado_por="responsable-sim", aprobada_en=DESDE, evidencia_id="ex-ref")

    def decidir(self, politicas, *, identidad=Identidad("A"), cobertura=None, autorizacion=None):
        return evaluar(
            self.crm.lectura.auditoria_id, self.evento, identidad,
            self.desconocida if autorizacion is None else autorizacion,
            (self.crm, self.documental) if cobertura is None else cobertura,
            politicas,
        )

    def test_precedencia_publicada(self):
        con_excepciones = replace(self.politica, excepciones=(self.pendiente, self.aprobada))
        cubiertas = (self.crm, replace(self.documental, estado="NO_DISPONIBLE"))
        self.assertEqual(self.decidir((con_excepciones,), cobertura=cubiertas).estado, Estado.INDETERMINADO)
        ambigua = self.decidir((con_excepciones,), identidad=Identidad(None, "IDENTIDAD_AMBIGUA"))
        self.assertEqual((ambigua.estado, ambigua.motivo), (Estado.INDETERMINADO, "IDENTIDAD_AMBIGUA"))
        self.assertEqual(self.decidir((con_excepciones,)).estado, Estado.EXCEPCION_VERIFICADA)
        pendiente = replace(self.politica, excepciones=(self.pendiente,))
        autorizada = DecisionAutorizacion(True, False, ("aut-ref",))
        self.assertEqual(self.decidir((pendiente,), autorizacion=autorizada).estado, Estado.INDETERMINADO)
        self.assertEqual(self.decidir((self.politica,), autorizacion=autorizada).estado, Estado.SIN_HALLAZGO)
        self.assertEqual(self.decidir((self.politica,)).estado, Estado.POSIBLE_INCONSISTENCIA)

    def test_excepcion_sin_aprobar_y_sin_autorizacion_deja_evento_indeterminado(self):
        politica = replace(self.politica, excepciones=(self.pendiente,))
        resultado = self.decidir((politica,))
        self.assertEqual((resultado.estado, resultado.motivo), (Estado.INDETERMINADO, "EXCEPCION_PENDIENTE"))

    def test_motor_detecta_inconsistencia_desde_la_revocacion_de_publicidad(self):
        efectiva = DESDE.replace(hour=12, minute=0, second=0, microsecond=0)
        publicidad = frozenset({"PUBLICIDAD"})
        autorizacion = VersionAutorizacion("AUT-A", "A", 1, publicidad, DESDE, HASTA, "aut-publicidad")
        revocacion = Revocacion("AUT-A", efectiva, publicidad, "rev-publicidad")

        for instante, estado, motivo, referencias in (
            (efectiva - timedelta(microseconds=1), Estado.SIN_HALLAZGO, "AUTORIZACION_APLICABLE",
             [self.evento.evidencia_id, autorizacion.evidencia_id]),
            (efectiva, Estado.POSIBLE_INCONSISTENCIA, "AUTORIZACION_NO_APLICABLE",
             [self.evento.evidencia_id, autorizacion.evidencia_id, revocacion.evidencia_id]),
        ):
            with self.subTest(instante=instante):
                evento = replace(self.evento, finalidad="PUBLICIDAD", instante=instante)
                decision = resolver_autorizacion("A", evento.finalidad, instante, (autorizacion,), (revocacion,))
                resultado = evaluar(
                    self.crm.lectura.auditoria_id, evento, Identidad("A"), decision,
                    (self.crm, self.documental), (self.politica,),
                )
                self.assertEqual((resultado.estado, resultado.motivo), (estado, motivo))
                self.assertCountEqual(resultado.evidencia_ids, referencias)

    def test_f06_sigue_indeterminado_y_conserva_versiones_y_evidencia(self):
        otra = replace(self.politica, politica_id="POL-SIM-02", version="2", excepciones=(self.aprobada,))
        conflicto = self.decidir((self.politica, otra))
        self.assertEqual(conflicto, self.decidir((otra, self.politica)))
        self.assertEqual((conflicto.estado, conflicto.motivo), (Estado.INDETERMINADO, "CONFLICTO_POLITICAS_F06"))
        self.assertEqual(
            [(r.politica_id, r.politica_version, r.estado) for r in conflicto.conflicto],
            [("POL-SIM-01", "2", Estado.POSIBLE_INCONSISTENCIA), ("POL-SIM-02", "2", Estado.EXCEPCION_VERIFICADA)],
        )
        self.assertIn("ex-ref", conflicto.evidencia_ids)
