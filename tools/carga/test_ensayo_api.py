"""Controles pequeños del instrumento, independientes del backend y de PostgreSQL."""

import asyncio
from contextlib import asynccontextmanager
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

import httpx

from ensayo_api import generar, rango_mas_cercano, resumir


class ClienteLento:
    @asynccontextmanager
    async def stream(self, metodo, url, **opciones):
        await opciones["extensions"]["trace"]("http11.send_request_body.complete", {})
        await asyncio.sleep(0.3)
        if metodo == "POST":
            identificador = opciones["headers"]["Idempotency-Key"]
            yield httpx.Response(202, json={"auditoriaId": identificador},
                                 headers={"Location": f"/auditorias/{identificador}"})
        elif "/trazas" in url:
            yield httpx.Response(200, json={"eventos": []})
        else:
            yield httpx.Response(200, json={"auditoriaId": "semilla", "evaluaciones": []})


class CalculoTests(TestCase):
    def test_rango_mas_cercano_con_treinta_muestras(self):
        self.assertEqual(rango_mas_cercano(list(range(30, 0, -1)), 95), 29)
        self.assertEqual(rango_mas_cercano(list(range(30, 0, -1)), 99), 30)
        self.assertIsNone(rango_mas_cercano([], 99))


class LlegadasTests(IsolatedAsyncioTestCase):
    async def test_las_respuestas_lentas_no_determinan_la_tasa_ofrecida(self):
        filas = []
        await generar(ClienteLento(), "RNF-01", 1, {}, "semilla", "control", filas.append)
        medicion = resumir(filas, "RNF-01", 1)
        self.assertEqual(medicion["filas"], 20)
        self.assertGreaterEqual(medicion["enviadas_en_ventana"], 18)
        self.assertGreaterEqual(medicion["p95_ms"], 300)
        self.assertFalse(medicion["perfil_completo"])

    async def test_el_cupo_agotado_deja_llegadas_sin_enviar_registradas(self):
        filas = []
        with patch("ensayo_api.CONCURRENCIA", 1):
            await generar(ClienteLento(), "RNF-01", 1, {}, "semilla", "control", filas.append)
        medicion = resumir(filas, "RNF-01", 1)
        sin_cupo = [f for f in filas if f.get("error") == "sin_cupo"]
        self.assertGreater(len(sin_cupo), 0)
        self.assertTrue(all("envio_ms" not in fila for fila in sin_cupo))
        self.assertEqual(medicion["filas"], 20)
        self.assertEqual(medicion["no_enviadas"] + medicion["enviadas_en_ventana"] + medicion["envios_tardios"], 20)
