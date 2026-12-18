"""RF-02: extracción documental con citas literales, sin fechas inventadas."""

from datetime import UTC, datetime
from email.message import Message
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from apoyo import esquema_de_prueba
from src.auditoria.agente import ejecutar_trabajo
from src.auditoria.evaluacion_snapshot import evaluar_snapshot
from src.auditoria.registro import listar_eventos
from src.auditoria.snapshot import cargar_snapshot, listar_evaluaciones
from src.auditoria.trabajos import aceptar_auditoria, reclamar_trabajo
from src.autorizaciones.extraccion import adaptar_autorizacion, fechas_en, validar_extraccion
from src.integraciones.cliente_mcp import ErrorMcp, abrir_mcp
from src.integraciones.extraccion_gemini import ErrorExtraccion, ExtractorGemini
from src.integraciones.modelo import DocumentoFuente, ReferenciaEvidencia
from src.persistencia import aplicar_migraciones, transaccion
from src.seguridad import Sesion

ORG = "ORG-SIM"
HASH = "a" * 64
EVIDENCIA = {"fuenteId": "documental", "idOrigenFicticio": "DOC-SIM-001",
             "localizador": "documental/DOC-SIM-001#p1", "hash": HASH}
LEGIBLE = (
    "AUTORIZACIÓN DE TRATAMIENTO DE DATOS PERSONALES. El titular del expediente autoriza "
    "el tratamiento de sus datos para la finalidad de facturación de los servicios contratados.",
    "La autorización rige desde el 1 de octubre de 2026 hasta el 1 de diciembre de 2026. "
    "Firma registrada en el expediente sintético.",
)
ILEGIBLE = (
    LEGIBLE[0],
    "La autorización rige desde el ▒▒ de ▒▒▒▒▒ de 20▒▒. Firma registrada en el expediente sintético.",
)


def documento(paginas=LEGIBLE, documento_id="DOC-SIM-001") -> DocumentoFuente:
    return DocumentoFuente(documentoId=documento_id, paginas=paginas,
                           evidencia={**EVIDENCIA, "idOrigenFicticio": documento_id})


def salida(*, desde=("2026-10-01", 2, "desde el 1 de octubre de 2026"),
           hasta=("2026-12-01", 2, "hasta el 1 de diciembre de 2026"),
           finalidad=("FACTURACION", 1, "para la finalidad de facturación"), tipo="AUTORIZACION"):
    soporte = lambda v: {"valor": v[0], "pagina": v[1], "cita": v[2]} if v else {"valor": "", "pagina": 0, "cita": ""}
    return {"tipo": tipo, "finalidades": [soporte(finalidad)] if finalidad else [],
            "desde": soporte(desde), "hasta": soporte(hasta), "efectivaDesde": soporte(None)}


class AdaptadorHd009Tests(TestCase):
    """Criterios HD-009-C01 y C02 del Golden Dataset."""

    def entrada(self, fecha):
        return {"id": "AUT-ILEGIBLE", "finalidad": "FACTURACION", "fechaInicio": fecha,
                "evidencia": {**EVIDENCIA, "idOrigenFicticio": "AUT-ILEGIBLE",
                              "localizador": "documental/AUT-ILEGIBLE#p2"}}

    def test_fecha_ilegible_queda_desconocida_con_la_misma_evidencia(self):
        entrada = self.entrada(None)
        registro = adaptar_autorizacion(entrada)
        self.assertEqual((registro.id, registro.tipo, registro.finalidades, registro.desde),
                         ("AUT-ILEGIBLE", "AUTORIZACION", ("FACTURACION",), None))
        self.assertEqual(registro.evidencia, ReferenciaEvidencia.model_validate(entrada["evidencia"]))

    def test_fecha_iso_utc_se_conserva_exacta(self):
        registro = adaptar_autorizacion(self.entrada("2026-11-01T09:00:00Z"))
        self.assertEqual(registro.desde, datetime(2026, 11, 1, 9, tzinfo=UTC))
        self.assertEqual(registro.evidencia.localizador, "documental/AUT-ILEGIBLE#p2")


class ValidacionExtraccionTests(TestCase):
    def test_documento_legible_produce_registro_con_campos_y_citas(self):
        resultado = validar_extraccion(documento(), salida(), modelo="gemini-sintetico")
        self.assertEqual((resultado["estado"], resultado["paginas"]), ("EXTRAIDA", 2))
        self.assertEqual(resultado["registro"], {
            "id": "DOC-SIM-001", "tipo": "AUTORIZACION", "finalidades": ["FACTURACION"],
            "desde": "2026-10-01T00:00:00Z", "hasta": "2026-12-01T00:00:00Z", "efectivaDesde": None,
            "evidencia": EVIDENCIA,
        })
        self.assertEqual({(c["campo"], c["pagina"]) for c in resultado["citas"]},
                         {("finalidad", 1), ("desde", 2), ("hasta", 2)})

    def test_rf02_fecha_ilegible_queda_desconocida_y_conserva_la_referencia(self):
        resultado = validar_extraccion(documento(ILEGIBLE), salida(desde=None, hasta=None))
        self.assertEqual(resultado["estado"], "EXTRAIDA")
        self.assertIsNone(resultado["registro"]["desde"])
        self.assertIsNone(resultado["registro"]["hasta"])
        self.assertEqual(resultado["registro"]["evidencia"], EVIDENCIA)

    def test_fecha_sin_respaldo_literal_no_se_inventa(self):
        casos = {
            "cita sin la fecha": ("2026-10-01", 2, "Firma registrada en el expediente sintético."),
            "fecha distinta a la citada": ("2026-10-02", 2, "desde el 1 de octubre de 2026"),
            "cita ausente del documento": ("2026-10-01", 2, "desde el 1 de octubre de 2026 inclusive"),
            "cita en otra página": ("2026-10-01", 1, "desde el 1 de octubre de 2026"),
            "fecha sobre texto ilegible": ("2026-10-01", 2, "desde el ▒▒ de ▒▒▒▒▒ de 20▒▒"),
        }
        for nombre, desde in casos.items():
            with self.subTest(nombre):
                paginas = ILEGIBLE if "ilegible" in nombre else LEGIBLE
                resultado = validar_extraccion(documento(paginas), salida(desde=desde))
                self.assertEqual(resultado["estado"], "EXTRAIDA")
                self.assertIsNone(resultado["registro"]["desde"])
                self.assertNotIn("desde", {c["campo"] for c in resultado["citas"]})

    def test_sin_finalidad_respaldada_se_abstiene(self):
        casos = {
            "cita inexistente": ("FACTURACION", 1, "para publicidad y mercadeo"),
            "fuera del catálogo": ("PERFILAMIENTO", 1, "para la finalidad de facturación"),
            "sin finalidad": None,
        }
        for nombre, finalidad in casos.items():
            with self.subTest(nombre):
                resultado = validar_extraccion(documento(), salida(finalidad=finalidad))
                self.assertEqual((resultado["estado"], resultado["motivo"], resultado["registro"]),
                                 ("ABSTENCION", "SOPORTE_INSUFICIENTE", None))

    def test_tipo_no_determinable_o_revocacion_sin_fecha_se_abstienen(self):
        self.assertEqual(validar_extraccion(documento(), salida(tipo="NO_DETERMINABLE"))["estado"], "ABSTENCION")
        revocacion = validar_extraccion(documento(), salida(tipo="REVOCACION"))
        self.assertEqual((revocacion["estado"], revocacion["motivo"]), ("ABSTENCION", "FECHA_REVOCACION_DESCONOCIDA"))

    def test_fechas_en_reconoce_iso_y_espanol(self):
        self.assertEqual({d.isoformat() for d in fechas_en("Del 2026-10-01 al 1 de Diciembre de 2026.")},
                         {"2026-10-01", "2026-12-01"})
        self.assertEqual(fechas_en("31 de febrero de 2026 y 2026-13-01"), set())


def respuesta_gemini(contenido: dict) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(contenido)}]}}]}


class ExtractorGeminiTests(TestCase):
    ENTORNO = {"GEMINI_EXTRACCION_API_KEY": "clave-ficticia-extraccion", "GEMINI_EXTRACCION_MODEL": "gemini-sintetico"}

    def test_envia_solo_el_texto_y_la_clave_va_en_el_encabezado(self):
        llamadas = []

        def transporte(url, cuerpo, clave, timeout):
            llamadas.append((url, cuerpo, clave))
            return respuesta_gemini(salida())

        resultado = ExtractorGemini(transporte=transporte, entorno=self.ENTORNO).extraer(
            documento(), ("FACTURACION", "PUBLICIDAD"))
        self.assertEqual(resultado, salida())
        (url, cuerpo, clave), = llamadas
        texto = json.dumps(cuerpo, ensure_ascii=False)
        self.assertTrue(url.endswith("/models/gemini-sintetico:generateContent"))
        self.assertEqual(clave, "clave-ficticia-extraccion")
        self.assertNotIn("clave-ficticia-extraccion", texto)
        for pagina in LEGIBLE:
            self.assertIn(pagina, texto)
        for identificador in ("T-SIM-001", "DOC-SIM-001", HASH, "documental/"):
            self.assertNotIn(identificador, texto)

    def test_reintenta_429_y_luego_clasifica_el_fallo(self):
        intentos = []

        def saturado(url, cuerpo, clave, timeout):
            intentos.append(1)
            if len(intentos) < 3:
                raise HTTPError(url, 429, "Too Many Requests", Message(), None)
            return respuesta_gemini(salida())

        extractor = ExtractorGemini(transporte=saturado, pausas=(0, 0), entorno=self.ENTORNO)
        self.assertEqual(extractor.extraer(documento(), ("FACTURACION",)), salida())
        self.assertEqual(len(intentos), 3)

        def caido(url, cuerpo, clave, timeout):
            raise HTTPError(url, 500, "detalle interno del proveedor", Message(), None)

        with self.assertRaises(ErrorExtraccion) as error:
            ExtractorGemini(transporte=caido, pausas=(0, 0), entorno=self.ENTORNO).extraer(documento(), ("FACTURACION",))
        self.assertEqual(error.exception.codigo, "ERROR_PROVEEDOR")
        self.assertNotIn("detalle interno", str(error.exception))

    def test_sin_configuracion_o_con_respuesta_invalida(self):
        for entorno, codigo in (({}, "PROVEEDOR_NO_CONFIGURADO"),
                                ({"GEMINI_EXTRACCION_API_KEY": "x"}, "MODELO_NO_CONFIGURADO")):
            with self.subTest(codigo), self.assertRaises(ErrorExtraccion) as error:
                ExtractorGemini(entorno=entorno).extraer(documento(), ("FACTURACION",))
            self.assertEqual(error.exception.codigo, codigo)
        roto = lambda *_: {"candidates": [{"content": {"parts": [{"text": "no es json"}]}}]}
        with self.assertRaises(ErrorExtraccion) as error:
            ExtractorGemini(transporte=roto, entorno=self.ENTORNO).extraer(documento(), ("FACTURACION",))
        self.assertEqual(error.exception.codigo, "RESPUESTA_INVALIDA")

    def test_no_usa_la_clave_de_p3(self):
        with self.assertRaises(ErrorExtraccion) as error:
            ExtractorGemini(entorno={"GEMINI_API_KEY": "clave-p3", "GEMINI_MODEL": "gemini-sintetico"}).extraer(
                documento(), ("FACTURACION",))
        self.assertEqual(error.exception.codigo, "PROVEEDOR_NO_CONFIGURADO")


def evidencia(fuente, identificador):
    return {"fuenteId": fuente, "idOrigenFicticio": identificador, "localizador": f"{fuente}/{identificador}",
            "hash": sha256(identificador.encode()).hexdigest()}


def fixture_documental() -> dict:
    eventos = [
        {"eventoId": f"EV-DOC-{n}", "identificadorFicticio": titular, "instante": "2026-11-01T09:00:00Z",
         "finalidad": "FACTURACION", "evidencia": evidencia("crm", f"CRM-DOC-{n}")}
        for n, titular in ((1, "T-SIM-001"), (2, "T-SIM-002"))
    ]
    historial = {
        titular: [{"id": doc, "tipo": "DOCUMENTO", "paginas": 2, "evidencia": evidencia("documental", doc)}]
        for titular, doc in (("T-SIM-001", "DOC-LEGIBLE"), ("T-SIM-002", "DOC-ILEGIBLE"))
    }
    return {"organizacionId": ORG, "solicitud": {}, "eventos": eventos, "historial": historial,
            "fallosDocumentales": {},
            "documentos": {"DOC-LEGIBLE": {"paginas": list(LEGIBLE)}, "DOC-ILEGIBLE": {"paginas": list(ILEGIBLE)}}}


class ExtractorDoble:
    """Simula al proveedor: fecha legible en un documento, ilegible en el otro."""

    modelo = "gemini-sintetico"

    def __init__(self, *, falla=None):
        self.documentos = []
        self.falla = falla

    def extraer(self, documento, finalidades):
        self.documentos.append(documento)
        if self.falla == documento.documentoId:
            raise ErrorExtraccion("TIMEOUT_PROVEEDOR")
        if documento.documentoId == "DOC-ILEGIBLE":
            return salida(desde=None, hasta=None)
        return salida()


class FlujoDocumentalTests(TestCase):
    def setUp(self):
        self.enterContext(esquema_de_prueba())
        aplicar_migraciones()
        self.dir = Path(self.enterContext(TemporaryDirectory()))
        self.ruta = self.dir / "fuentes.json"
        self.ruta.write_text(json.dumps(fixture_documental()), encoding="utf-8")
        self.sesion = Sesion("auditor-sim", ORG, "AUDITOR")

    def ejecutar(self, extractor):
        auditoria_id = aceptar_auditoria(
            self.sesion, "clave-doc", datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 2, tzinfo=UTC),
            ["crm", "documental"],
        )
        estado = ejecutar_trabajo(reclamar_trabajo(), self.ruta, pausas=(0, 0), extractor=extractor)
        return auditoria_id, estado, {e["evento_id"]: e for e in listar_evaluaciones(ORG, auditoria_id)}

    def test_mcp_lista_tres_herramientas_y_el_historial_no_trae_el_texto(self):
        with abrir_mcp(ORG, self.ruta) as cliente:
            self.assertCountEqual(cliente.listar_herramientas(),
                                  ["listar_eventos", "consultar_historial", "leer_documento"])
            pagina = cliente.consultar_historial("T-SIM-001", datetime(2026, 11, 2, tzinfo=UTC))
            self.assertNotIn("rige desde", pagina.model_dump_json())
            self.assertEqual(cliente.leer_documento("DOC-LEGIBLE").paginas, LEGIBLE)
            with self.assertRaises(ErrorMcp) as error:
                cliente.leer_documento("DOC-INEXISTENTE")
            self.assertEqual(error.exception.codigo, "CONSULTA_INVALIDA")

    def test_rf02_extrae_evalua_y_sella_sin_persistir_el_texto(self):
        extractor = ExtractorDoble()
        auditoria_id, estado, evaluaciones = self.ejecutar(extractor)
        self.assertEqual(estado, "COMPLETADA")
        self.assertEqual(sorted(d.documentoId for d in extractor.documentos), ["DOC-ILEGIBLE", "DOC-LEGIBLE"])
        legible, ilegible = evaluaciones["EV-DOC-1"], evaluaciones["EV-DOC-2"]
        self.assertEqual(legible["estado"], "SIN_HALLAZGO")
        self.assertIn("DOC-LEGIBLE", legible["evidencia_ids"])
        self.assertEqual(ilegible["estado"], "INDETERMINADO")
        self.assertIn("DOC-ILEGIBLE", ilegible["evidencia_ids"])

        snapshot = cargar_snapshot(ORG, auditoria_id)
        extracciones = {e["documentoId"]: e for e in snapshot.contenido["extracciones"]}
        self.assertEqual(extracciones["DOC-LEGIBLE"]["registro"]["desde"], "2026-10-01T00:00:00Z")
        self.assertIsNone(extracciones["DOC-ILEGIBLE"]["registro"]["desde"])
        with transaccion() as conexion:
            almacenado = json.dumps(conexion.execute(
                "SELECT array_agg(items::text) FROM coberturas").fetchone()[0], ensure_ascii=False)
        texto_snapshot = json.dumps(snapshot.contenido, ensure_ascii=False)
        for frase in ("Firma registrada en el expediente", "AUTORIZACIÓN DE TRATAMIENTO"):
            self.assertNotIn(frase, almacenado)
            self.assertNotIn(frase, texto_snapshot)
        llamadas = {e["detalles"]["herramienta"] for e in listar_eventos(ORG, auditoria_id)
                    if e["tipo_evento"] == "MCP_RESULTADO" and e["detalles"]["metodo"] == "tools/call"}
        self.assertEqual(llamadas, {"listar_eventos", "consultar_historial", "leer_documento"})

    def test_p2_reevalua_las_extracciones_selladas_sin_volver_a_extraer(self):
        auditoria_id, _, evaluaciones = self.ejecutar(ExtractorDoble())
        snapshot = cargar_snapshot(ORG, auditoria_id)
        with patch("src.integraciones.extraccion_gemini.ExtractorGemini.extraer",
                   side_effect=AssertionError("P2 no debe extraer")):
            resultados, parcial = evaluar_snapshot(snapshot.contenido)
        self.assertFalse(parcial)
        self.assertEqual({r.evento_id: r.estado.value if hasattr(r.estado, "value") else r.estado for r in resultados},
                         {k: v["estado"] for k, v in evaluaciones.items()})

    def test_fallo_tecnico_deja_el_evento_indeterminado_y_la_auditoria_parcial(self):
        auditoria_id, estado, evaluaciones = self.ejecutar(ExtractorDoble(falla="DOC-LEGIBLE"))
        self.assertEqual(estado, "COMPLETADA_PARCIAL")
        self.assertEqual(evaluaciones["EV-DOC-1"]["estado"], "INDETERMINADO")
        extraccion, = [e for e in cargar_snapshot(ORG, auditoria_id).contenido["extracciones"]
                       if e["documentoId"] == "DOC-LEGIBLE"]
        self.assertEqual((extraccion["estado"], extraccion["motivo"], extraccion["registro"]),
                         ("ERROR", "TIMEOUT_PROVEEDOR", None))
