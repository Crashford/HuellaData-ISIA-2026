"""Mide el trabajo de auditoría real con un fixture de MCP y marcas PostgreSQL."""

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import platform
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4


AUDITORIAS = 30
EVENTOS = 100
REGISTROS = 20
CADENCIA_S = 1
SONDEO_S = 0.5
OBSERVACION_S = 240
HTTP_TIMEOUT_S = 5
TERMINALES = {"COMPLETADA", "COMPLETADA_PARCIAL", "FALLIDA"}
ORG = "ORG-SIM"
TITULARES = ("T-SIM-001", "T-SIM-002", "T-SIM-003")
SOLICITUD = {"desde": "2026-11-01T00:00:00Z", "hasta": "2026-11-02T00:00:00Z", "fuentes": ["crm", "documental"]}


def evidencia(fuente, identificador):
    return {"fuenteId": fuente, "idOrigenFicticio": identificador, "localizador": f"{fuente}/{identificador}",
            "hash": sha256(identificador.encode()).hexdigest()}


def generar_fixture():
    eventos = []
    historial = {titular: [] for titular in TITULARES}
    for n in range(EVENTOS):
        instante = datetime(2026, 11, 1, 8, tzinfo=UTC) + timedelta(minutes=n)
        eventos.append({"eventoId": f"RNF02-EV-{n:03d}", "identificadorFicticio": TITULARES[n % 3],
                        "instante": instante.isoformat(), "finalidad": ("FACTURACION", "PUBLICIDAD")[n % 2],
                        "evidencia": evidencia("crm", f"RNF02-CRM-{n:03d}")})
    for n in range(REGISTROS):
        historial[TITULARES[n % 3]].append({
            "id": f"RNF02-AUT-{n:02d}", "tipo": "AUTORIZACION", "finalidades": ["FACTURACION"],
            "desde": "2026-10-01T00:00:00Z", "hasta": "2026-12-01T00:00:00Z",
            "evidencia": evidencia("documental", f"RNF02-DOC-{n:02d}"),
        })
    return {"organizacionId": ORG, "solicitud": SOLICITUD, "eventos": eventos,
            "historial": historial, "fallosDocumentales": {}}


def solicitar(opener, url, token, fila):
    peticion = Request(f"{url}/auditorias", method="POST", data=json.dumps(SOLICITUD).encode(), headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "Idempotency-Key": fila["clave_idempotencia"],
    })
    try:
        with opener.open(peticion, timeout=HTTP_TIMEOUT_S) as respuesta:
            fila["http"] = respuesta.status
            auditoria_id = json.load(respuesta).get("auditoriaId")
            if respuesta.status == 202 and auditoria_id and respuesta.headers.get("Location") == f"/auditorias/{auditoria_id}":
                fila["id_http"] = auditoria_id
            else:
                fila["error_envio"] = "respuesta_inesperada"
    except HTTPError as error:
        fila.update(http=error.code, error_envio="error_http")
    except (URLError, OSError, ValueError) as error:
        fila["error_envio"] = type(error).__name__


def enviar(url, token, corrida):
    opener = build_opener(ProxyHandler({}))
    inicio = monotonic()
    filas = []
    for n in range(AUDITORIAS):
        prevista = n * CADENCIA_S
        sleep(max(0, inicio + prevista - monotonic()))
        fila = {"n": n + 1, "clave_idempotencia": f"rnf02-{corrida}-{n + 1}",
                "envio_previsto_s": prevista, "envio_real_s": round(monotonic() - inicio, 6),
                "http": None, "id_http": None}
        solicitar(opener, url, token, fila)
        filas.append(fila)
    return filas


def observar(conexion, actor):
    limite = conexion.execute("SELECT clock_timestamp() + (%s * interval '1 second')", (OBSERVACION_S,)).fetchone()[0]
    consultas = 0
    while True:
        observadas = conexion.execute("""
            SELECT a.clave_idempotencia, a.auditoria_id, o.ocurrido_en, a.estado, a.terminada_en
            FROM auditorias a LEFT JOIN outbox_auditoria o
                ON (o.org_id, o.agregado_id, o.tipo) = (a.org_id, a.auditoria_id, 'AuditoriaSolicitada')
            WHERE a.org_id = %s AND a.solicitante_id = %s
        """, (ORG, actor)).fetchall()
        consultas += 1
        ahora = conexion.execute("SELECT clock_timestamp()").fetchone()[0]
        if (len(observadas) == AUDITORIAS and all(f[3] in TERMINALES for f in observadas)) or ahora >= limite:
            return {f[0]: f[1:] for f in observadas}, limite, ahora, consultas
        sleep(SONDEO_S)


def verificar_volumen(conexion, auditoria_id, fixture):
    snapshot = conexion.execute("""
        SELECT contenido FROM snapshots_auditoria WHERE org_id = %s AND auditoria_id = %s
    """, (ORG, auditoria_id)).fetchone()
    datos = snapshot[0] if snapshot else {}
    eventos_snapshot = [e["eventoId"] for e in datos.get("eventos", [])]
    documentos_snapshot = [d["id"] for c in datos.get("coberturas", []) if c["lectura"]["fuente_id"] == "documental"
                           for d in c["items"]]
    captura = conexion.execute("""
        SELECT fuente_id, estado, items FROM coberturas WHERE org_id = %s AND auditoria_id = %s
    """, (ORG, auditoria_id)).fetchall()
    crm = [e["eventoId"] for fuente, _, items in captura if fuente == "crm" for e in items]
    historial = [d["id"] for fuente, _, items in captura if fuente == "documental" for d in items]
    evaluaciones = conexion.execute("""
        SELECT evento_id, estado, evidencia_ids FROM evaluaciones_auditoria
        WHERE org_id = %s AND auditoria_id = %s
    """, (ORG, auditoria_id)).fetchall()
    ids_evaluados = [e[0] for e in evaluaciones]
    referencias_usadas = {r for _, _, referencias in evaluaciones for r in referencias}
    eventos = Counter(e["eventoId"] for e in fixture["eventos"])
    documentos = [d for registros in fixture["historial"].values() for d in registros]
    registros = Counter(d["id"] for d in documentos)
    referencias = {d["evidencia"]["idOrigenFicticio"] for d in documentos}
    return {
        "eventos_capturados": len(crm), "eventos_en_snapshot": len(eventos_snapshot),
        "registros_documentales_capturados": len(historial), "registros_documentales_en_snapshot": len(documentos_snapshot),
        "evaluaciones": len(evaluaciones), "evaluaciones_por_estado": dict(Counter(e[1] for e in evaluaciones)),
        "registros_documentales_referenciados": len(referencias & referencias_usadas),
        "ids_eventos_coinciden": eventos == Counter(crm) == Counter(eventos_snapshot) == Counter(ids_evaluados),
        "ids_registros_coinciden": registros == Counter(historial) == Counter(documentos_snapshot),
        "todas_las_referencias_documentales_presentes": referencias <= referencias_usadas,
        "coberturas": dict(Counter(f"{fuente}:{estado}" for fuente, estado, _ in captura)),
    }


def completar(filas, observadas, limite, conexion, fixture):
    for fila in filas:
        auditoria_id, aceptada, estado, terminada = observadas.get(fila["clave_idempotencia"], (None,) * 4)
        fila.update(auditoria_id=auditoria_id, estado=estado,
                    id_http_coincide=auditoria_id is not None and auditoria_id == fila["id_http"],
                    aceptada_en=aceptada.isoformat() if aceptada else None,
                    terminada_en=terminada.isoformat() if terminada else None,
                    terminal_en_plazo=estado in TERMINALES and terminada is not None and terminada <= limite,
                    duracion_s=(terminada - aceptada).total_seconds() if aceptada and terminada else None)
        if auditoria_id:
            fila.update(verificar_volumen(conexion, auditoria_id, fixture))


def resumir(filas):
    duraciones = sorted(f["duracion_s"] for f in filas if f["terminal_en_plazo"] and f["duracion_s"] is not None)
    rangos = {f"p{p}": ceil(p * len(duraciones) / 100) for p in (95, 99)}
    valores = {f"{k}_s": duraciones[i - 1] if i else None for k, i in rangos.items()}
    return {
        "solicitudes": len(filas), "http_202": sum(f["http"] == 202 for f in filas),
        "aceptadas_en_base": sum(f["auditoria_id"] is not None for f in filas),
        "ids_http_coinciden": sum(f["id_http_coincide"] for f in filas),
        "ids_distintos_en_base": len({f["auditoria_id"] for f in filas if f["auditoria_id"]}),
        "no_aceptadas": sum(f["auditoria_id"] is None for f in filas),
        "terminales_en_plazo_por_estado": dict(Counter(f["estado"] for f in filas if f["terminal_en_plazo"])),
        "aceptadas_sin_terminal_en_plazo": sum(bool(f["auditoria_id"]) and not f["terminal_en_plazo"] for f in filas),
        "terminales_observadas_fuera_de_plazo": sum(f["estado"] in TERMINALES and not f["terminal_en_plazo"] for f in filas),
        "muestras": len(duraciones), "rangos": rangos, **valores,
        "umbral_medido_cumplido": bool(duraciones) and valores["p95_s"] <= 90 and valores["p99_s"] <= 180,
        "auditorias_con_volumen_verificado": sum(bool(f.get("ids_eventos_coinciden")) and bool(f.get("ids_registros_coinciden"))
                                                 and bool(f.get("todas_las_referencias_documentales_presentes")) for f in filas),
        "documentos_procesados": 0, "paginas_procesadas": 0, "aceptacion_formal": "PENDIENTE_EXTRACCION_DOCUMENTAL",
    }


def ejecutar(salida, fixture_ruta, url):
    import psycopg
    from src.seguridad import Sesion, crear_sesion

    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_MODEL"):
        raise RuntimeError("El ensayo requiere Gemini deshabilitado")
    contenido = fixture_ruta.read_bytes()
    fixture = json.loads(contenido)
    if fixture != generar_fixture():
        raise ValueError("El fixture debe coincidir con el perfil del ensayo")
    corrida = uuid4().hex
    actor = f"rnf02-{corrida}"
    token = crear_sesion(Sesion(actor, ORG, "AUDITOR"), datetime.now(UTC) + timedelta(hours=1))
    print(f"Inicio de {AUDITORIAS} solicitudes", flush=True)
    filas = enviar(url, token, corrida)
    with (salida / "muestras.jsonl").open("x", encoding="utf-8") as archivo:
        with psycopg.connect(autocommit=True, connect_timeout=5) as conexion:
            observadas, limite, ahora, consultas = observar(conexion, actor)
            completar(filas, observadas, limite, conexion, fixture)
        for fila in filas:
            archivo.write(json.dumps(fila, ensure_ascii=False) + "\n")
    resultado = {
        "corrida": corrida, "fixture_sha256": sha256(contenido).hexdigest(), "python": platform.python_version(),
        "cadencia_objetivo_s": CADENCIA_S, "plazo_http_s": HTTP_TIMEOUT_S, "sondeo_s": SONDEO_S,
        "plazo_tras_ultimo_post_s": OBSERVACION_S, "limite_en": limite.isoformat(),
        "ultimo_sondeo_en": ahora.isoformat(), "consultas_sondeo": consultas, "medicion": resumir(filas),
    }
    with (salida / "resumen.json").open("x", encoding="utf-8") as archivo:
        json.dump(resultado, archivo, indent=2, ensure_ascii=False)
        archivo.write("\n")
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    acciones = parser.add_mutually_exclusive_group(required=True)
    acciones.add_argument("--generar-fixture", type=Path)
    acciones.add_argument("--salida", type=Path)
    acciones.add_argument("--recalcular", type=Path)
    parser.add_argument("--fixture", type=Path, default=Path("/ensayo/fixture.json"))
    parser.add_argument("--url", default="http://api:8000")
    args = parser.parse_args()
    if args.generar_fixture:
        with args.generar_fixture.open("x", encoding="utf-8", newline="\n") as archivo:
            json.dump(generar_fixture(), archivo, indent=2)
            archivo.write("\n")
    elif args.recalcular:
        with args.recalcular.open(encoding="utf-8") as archivo:
            print(json.dumps(resumir([json.loads(linea) for linea in archivo]), indent=2))
    else:
        ejecutar(args.salida, args.fixture, args.url)


if __name__ == "__main__":
    main()
