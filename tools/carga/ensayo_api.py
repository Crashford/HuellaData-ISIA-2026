"""Genera llegadas HTTP a tasa abierta y conserva una fila por llegada prevista."""

import argparse
import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
import gzip
import json
from math import ceil
import os
from pathlib import Path
import platform
import sys
from uuid import uuid4

import httpx

PERFILES = {"RNF-01": 20, "RNF-03": 22}
MEZCLA = ("estado", "trazas", "encolar", "estado", "trazas")
CODIGOS_ESPERADOS = {"estado": 200, "trazas": 200, "encolar": 202}
TIMEOUT = 2.0
CONCURRENCIA = 128


def rango_mas_cercano(muestras, percentil):
    if not muestras:
        return None
    return sorted(muestras)[ceil(len(muestras) * percentil / 100) - 1]


def resumir(filas, requisito, segundos):
    limite_ms = segundos * 1000
    filas_enviadas = [f for f in filas if f.get("envio_ms") is not None]
    en_ventana = [f for f in filas_enviadas if f["envio_ms"] < limite_ms]
    completas = [f for f in en_ventana if f.get("respuesta_completa")]
    latencias = [f["latencia_ms"] for f in completas]
    exitos = sum(f["exito"] and f["fin_ms"] <= limite_ms for f in en_ventana)
    codigos = Counter(f["codigo"] for f in en_ventana if f.get("codigo") is not None)
    errores_5xx = sum(n for codigo, n in codigos.items() if 500 <= codigo <= 599)
    proporcion_5xx = 100 * errores_5xx / sum(codigos.values()) if codigos else None
    p95, p99 = (rango_mas_cercano(latencias, p) for p in (95, 99))
    esperadas = segundos * PERFILES[requisito]
    perfil_completo = (segundos == 600 and len(filas) == esperadas == len(en_ventana))
    cumple = (
        p95 is not None and p95 <= 300 and p99 <= 600 if requisito == "RNF-01"
        else exitos / segundos >= 20 and proporcion_5xx is not None and proporcion_5xx <= 1
    )
    por_ruta = {}
    for ruta in CODIGOS_ESPERADOS:
        previstas = [f for f in filas if f["ruta"] == ruta]
        enviadas = [f for f in en_ventana if f["ruta"] == ruta]
        por_ruta[ruta] = {
            "previstas_registradas": len(previstas),
            "enviadas_en_ventana": len(enviadas),
            "codigos_http": dict(sorted(Counter(f["codigo"] for f in enviadas if f.get("codigo") is not None).items())),
            "exitos_en_ventana": sum(f["exito"] and f["fin_ms"] <= limite_ms for f in enviadas),
            "exitos_en_drenaje": sum(f["exito"] and f["fin_ms"] > limite_ms for f in enviadas),
            "no_enviadas": sum(f.get("envio_ms") is None for f in previstas),
            "envios_tardios": sum(f["ruta"] == ruta and f["envio_ms"] >= limite_ms for f in filas_enviadas),
            "incidencias": dict(sorted(Counter(f["error"] for f in previstas if f.get("error")).items())),
        }
    return {
        "requisito": requisito, "duracion_programada_s": segundos,
        "rps_objetivo": PERFILES[requisito], "previstas": esperadas, "filas": len(filas),
        "enviadas_en_ventana": len(en_ventana), "sin_fila": esperadas - len(filas),
        "no_enviadas": len(filas) - len(filas_enviadas), "envios_tardios": len(filas_enviadas) - len(en_ventana),
        "rps_efectivas": len(en_ventana) / segundos, "exitos_en_ventana": exitos,
        "exitos_en_drenaje": sum(f["exito"] and f["fin_ms"] > limite_ms for f in en_ventana),
        "rps_exitosas": exitos / segundos, "respuestas_con_codigo": sum(codigos.values()),
        "respuestas_completas_para_percentiles": len(completas), "p95_ms": p95, "p99_ms": p99,
        "http_5xx": errores_5xx, "http_5xx_pct": proporcion_5xx,
        "timeouts": sum(f.get("error") == "timeout" for f in filas),
        "retraso_planificador_max_ms": max((f.get("retraso_ms", 0) for f in filas), default=0),
        "umbral_medido_cumplido": cumple, "perfil_completo": perfil_completo,
        "por_ruta": por_ruta,
    }


def respuesta_valida(ruta, status, headers, contenido, auditoria_id):
    if status != CODIGOS_ESPERADOS[ruta]:
        return False, None
    try:
        datos = json.loads(contenido)
    except (ValueError, UnicodeError):
        return False, None
    if not isinstance(datos, dict):
        return False, None
    if ruta == "estado":
        return datos.get("auditoriaId") == auditoria_id and isinstance(datos.get("evaluaciones"), list), None
    if ruta == "trazas":
        return isinstance(datos.get("eventos"), list), None
    creado = datos.get("auditoriaId")
    valido = isinstance(creado, str) and bool(creado) and headers.get("Location") == f"/auditorias/{creado}"
    return valido, creado if valido else None


async def preparar(cliente, solicitud, corrida):
    respuesta = await cliente.post("/auditorias", json=solicitud, headers={"Idempotency-Key": f"{corrida}-semilla"})
    respuesta.raise_for_status()
    auditoria_id = respuesta.json()["auditoriaId"]
    async with asyncio.timeout(120):
        while True:
            estado = await cliente.get(f"/auditorias/{auditoria_id}")
            estado.raise_for_status()
            if estado.json()["estado"] == "COMPLETADA_PARCIAL":
                break
            if estado.json()["estado"] == "FALLIDA":
                raise RuntimeError("Falló la auditoría sintética de partida")
            await asyncio.sleep(1)
    traza = await cliente.get(f"/auditorias/{auditoria_id}/trazas", params={"etapa": "P1", "limite": 20})
    traza.raise_for_status()
    if not traza.json()["eventos"]:
        raise RuntimeError("La auditoría de partida no tiene trazas")
    return auditoria_id


async def generar(cliente, requisito, segundos, solicitud, auditoria_id, corrida, guardar):
    reloj = asyncio.get_running_loop().time
    tasa = PERFILES[requisito]
    inicio = reloj()
    pendientes = set()
    ids = {auditoria_id}

    def ms(instante):
        return round((instante - inicio) * 1000, 4)

    async def solicitar(fila):
        async def rastrear(evento, _datos):
            if evento == "http11.send_request_body.complete":
                fila["envio_ms"] = ms(reloj())

        ruta = fila["ruta"]
        desde = reloj()
        opciones = {"extensions": {"trace": rastrear}}
        if ruta == "encolar":
            metodo, url = "POST", "/auditorias"
            opciones.update(json=solicitud, headers={"Idempotency-Key": f"{corrida}-{fila['n']}"})
        else:
            metodo, url = "GET", f"/auditorias/{auditoria_id}"
            if ruta == "trazas":
                url += "/trazas?etapa=P1&limite=20"
        try:
            async with asyncio.timeout(TIMEOUT):
                async with cliente.stream(metodo, url, **opciones) as respuesta:
                    fila["codigo"] = respuesta.status_code
                    cuerpo = await respuesta.aread()
                    fin = reloj()
                    fila.update(respuesta_completa=True, latencia_ms=round((fin - desde) * 1000, 4))
                    fila["exito"], creado = respuesta_valida(ruta, respuesta.status_code, respuesta.headers, cuerpo, auditoria_id)
                    if creado is not None:
                        fila["auditoria_creada"] = creado
                        if creado in ids:
                            fila.update(exito=False, error="auditoria_duplicada")
                        ids.add(creado)
                    if not fila["exito"] and "error" not in fila:
                        fila["error"] = "respuesta_inesperada"
        except (TimeoutError, httpx.TimeoutException):
            fila["error"] = "timeout"
        except httpx.RequestError as error:
            fila["error"] = type(error).__name__
        finally:
            fila["fin_ms"] = ms(fin if fila.get("respuesta_completa") else reloj())
            guardar(fila)

    for indice in range(segundos * tasa):
        prevista = inicio + indice / tasa
        await asyncio.sleep(max(0, prevista - reloj()))
        ahora = reloj()
        fila = {
            "n": indice, "ruta": MEZCLA[indice % len(MEZCLA)], "prevista_ms": ms(prevista),
            "retraso_ms": round((ahora - prevista) * 1000, 4), "exito": False,
        }
        if ahora >= inicio + segundos or ahora - prevista >= 1 / tasa:
            fila["error"] = "turno_vencido"
            guardar(fila)
        elif len(pendientes) >= CONCURRENCIA:
            fila["error"] = "sin_cupo"
            guardar(fila)
        else:
            tarea = asyncio.create_task(solicitar(fila))
            pendientes.add(tarea)
            tarea.add_done_callback(pendientes.remove)
    await asyncio.sleep(max(0, inicio + segundos - reloj()))
    await asyncio.gather(*pendientes)
    return round(reloj() - inicio, 4)


async def ejecutar(argumentos):
    # La sesión solo existe en memoria y en el PostgreSQL efímero del proyecto Compose.
    from src.seguridad import Sesion, crear_sesion

    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_MODEL"):
        raise RuntimeError("El ensayo requiere Gemini deshabilitado")
    salida = argumentos.salida
    salida.mkdir(parents=True, exist_ok=True)
    corrida = uuid4().hex
    datos = json.loads(argumentos.datos.read_text(encoding="utf-8"))
    token = crear_sesion(Sesion(f"carga-{corrida}", datos["organizacionId"], "AUDITOR"),
                        datetime.now(UTC) + timedelta(hours=1))
    limites = httpx.Limits(max_connections=CONCURRENCIA, max_keepalive_connections=CONCURRENCIA)
    async with httpx.AsyncClient(base_url=argumentos.url, trust_env=False, http2=False,
                                 headers={"Authorization": f"Bearer {token}"},
                                 timeout=TIMEOUT, limits=limites) as cliente:
        auditoria_id = await preparar(cliente, datos["solicitud"], corrida)
        inicio = datetime.now(UTC).isoformat()
        print(f"{argumentos.requisito}: inicio {inicio}, semilla lista", flush=True)
        filas = []
        with gzip.open(salida / "muestras.jsonl.gz", "xt", encoding="utf-8") as archivo:
            def guardar(fila):
                filas.append(fila)
                archivo.write(json.dumps(fila, separators=(",", ":")) + "\n")
                if len(filas) % 500 == 0:
                    archivo.flush()
                    print(f"{argumentos.requisito}: {len(filas)} llegadas registradas", flush=True)

            duracion_total = await generar(cliente, argumentos.requisito, argumentos.segundos,
                                           datos["solicitud"], auditoria_id, corrida, guardar)

    resultado = resumir(filas, argumentos.requisito, argumentos.segundos)
    evidencia = {
        "inicio_utc": inicio, "fin_utc": datetime.now(UTC).isoformat(), "duracion_con_drenaje_s": duracion_total,
        "corrida": corrida, "auditoria_semilla": auditoria_id, "solicitud_sintetica": datos["solicitud"],
        "url": argumentos.url, "concurrencia_maxima": CONCURRENCIA, "timeout_s": TIMEOUT,
        "python": platform.python_version(), "httpx": httpx.__version__,
        "medicion": resultado,
    }
    informe = json.dumps(evidencia, indent=2)
    (salida / "resumen.json").write_text(informe + "\n", encoding="utf-8")
    print(informe, flush=True)


def main():
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("requisito", choices=PERFILES)
    analizador.add_argument("salida", type=Path)
    analizador.add_argument("--segundos", type=int, default=600)
    analizador.add_argument("--url", default="http://api:8000")
    analizador.add_argument("--datos", type=Path, default=Path("/ensayo/auditoria_abc.json"))
    analizador.add_argument("--recalcular", action="store_true")
    argumentos = analizador.parse_args()
    if not 1 <= argumentos.segundos <= 600:
        analizador.error("--segundos debe estar entre 1 y 600")
    if argumentos.recalcular:
        with gzip.open(argumentos.salida / "muestras.jsonl.gz", "rt", encoding="utf-8") as archivo:
            medicion = resumir([json.loads(linea) for linea in archivo], argumentos.requisito, argumentos.segundos)
        print(json.dumps(medicion, indent=2))
        return
    asyncio.run(ejecutar(argumentos))


if __name__ == "__main__":
    sys.exit(main())
