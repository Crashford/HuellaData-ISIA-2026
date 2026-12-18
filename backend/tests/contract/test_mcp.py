import importlib.util
import json
from queue import Empty, Queue
import subprocess
from threading import Thread
from unittest import TestCase

from apoyo_p1 import SOLICITUD, proceso

MODULO = "src.integraciones.servidor_mcp"
PROTOCOLO = "2025-11-25"


class ContratoMcpTests(TestCase):
    def setUp(self):
        try:
            spec = importlib.util.find_spec(MODULO)
        except ModuleNotFoundError as exc:
            if exc.name != "src.integraciones":
                raise
            spec = None
        self.assertIsNotNone(spec, "Servidor stdio de solo lectura pendiente en T008.")
        self.servidor = self.enterContext(
            proceso(
                MODULO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                encoding="utf-8",
            )
        )
        self.lineas = Queue()
        Thread(target=self.recibir, daemon=True).start()
        self.siguiente_id = 0

    def recibir(self):
        for linea in self.servidor.stdout:
            self.lineas.put(linea)
        self.lineas.put(None)

    def enviar(self, metodo, parametros, *, espera_respuesta=True):
        mensaje = {"jsonrpc": "2.0", "method": metodo, "params": parametros}
        if espera_respuesta:
            self.siguiente_id += 1
            mensaje["id"] = self.siguiente_id
        self.servidor.stdin.write(json.dumps(mensaje) + "\n")
        self.servidor.stdin.flush()
        if espera_respuesta:
            try:
                linea = self.lineas.get(timeout=8)
            except Empty:
                self.fail(f"El servidor MCP no respondió a {metodo}.")
            self.assertIsNotNone(linea, f"El servidor MCP se cerró durante {metodo}.")
            respuesta = json.loads(linea)
            self.assertEqual(respuesta["id"], mensaje["id"])
            self.assertEqual(respuesta["jsonrpc"], "2.0")
            return respuesta

    def negociar(self):
        respuesta = self.enviar(
            "initialize",
            {
                "protocolVersion": PROTOCOLO, "capabilities": {},
                "clientInfo": {"name": "contrato-huelladata", "version": "0.1"},
            },
        )
        self.assertEqual(respuesta["result"]["protocolVersion"], PROTOCOLO)
        self.assertIn("tools", respuesta["result"]["capabilities"])
        self.enviar("notifications/initialized", {}, espera_respuesta=False)

    def llamar(self, herramienta, **argumentos):
        return self.enviar("tools/call", {"name": herramienta, "arguments": argumentos})

    def datos(self, respuesta):
        self.assertNotIn("error", respuesta)
        resultado = respuesta["result"]
        self.assertFalse(resultado.get("isError", False))
        return resultado["structuredContent"]

    def test_negocia_y_descubre_solo_las_dos_herramientas_de_lectura(self):
        self.negociar()
        herramientas = self.enviar("tools/list", {})["result"]["tools"]
        self.assertCountEqual([t["name"] for t in herramientas], ["listar_eventos", "consultar_historial", "leer_documento"])
        for herramienta in herramientas:
            self.assertEqual(herramienta["inputSchema"]["type"], "object")
            self.assertEqual(herramienta["outputSchema"]["type"], "object")

    def test_lectura_paginada_y_rechazo_de_escritura_sin_cambiar_datos(self):
        self.negociar()
        intervalo = {k: SOLICITUD[k] for k in ("desde", "hasta")}
        primera = self.datos(self.llamar("listar_eventos", **intervalo, limite=2))
        self.assertEqual(len(primera["items"]), 2)
        cursor = primera["siguienteCursor"]
        self.assertTrue(cursor)
        segunda = self.datos(self.llamar("listar_eventos", **intervalo, cursor=cursor, limite=2))
        self.assertCountEqual(
            [e["eventoId"] for e in primera["items"] + segunda["items"]],
            ["EV-SIM-001", "EV-SIM-002", "EV-SIM-003"],
        )
        self.assertFalse(segunda.get("siguienteCursor"))
        denegada = self.llamar("crear_evento", eventoId="EV-SIM-004")
        self.assertIn("error", denegada)
        self.assertEqual(denegada["error"]["code"], -32602)
        completa = self.datos(self.llamar("listar_eventos", **intervalo, limite=10))
        self.assertCountEqual(completa["items"], primera["items"] + segunda["items"])

    def test_fallo_documental_mcp_afecta_unicamente_al_caso_c(self):
        self.negociar()
        for titular in ("T-SIM-001", "T-SIM-002"):
            datos = self.datos(
                self.llamar("consultar_historial", identificadorFicticio=titular, hasta=SOLICITUD["hasta"], limite=10)
            )
            self.assertEqual(len(datos["items"]), 1)
            self.assertEqual(datos["items"][0]["finalidades"], ["FACTURACION"])
        c = self.llamar("consultar_historial", identificadorFicticio="T-SIM-003", hasta=SOLICITUD["hasta"], limite=10)
        self.assertTrue(c["result"]["isError"])
        self.assertIn("FUENTE_NO_DISPONIBLE", json.dumps(c["result"]))
