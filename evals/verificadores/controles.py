"""Controles estáticos y contratos públicos del piloto."""

import ast
from dataclasses import fields
from importlib.util import resolve_name
from pathlib import Path
import sys


def coincidencia(modulo, prefijos):
    return any(modulo == p or modulo.startswith(f"{p}.") for p in prefijos)


def dependencias(nodo, paquete):
    if isinstance(nodo, ast.Import):
        return [a.name for a in nodo.names]
    if not isinstance(nodo, ast.ImportFrom):
        return []
    nombre = nodo.module or ""
    base = resolve_name("." * nodo.level + nombre, paquete) if nodo.level else nombre
    return [f"{base}.{a.name}" for a in nodo.names]


def arquitectura():
    puras = {"src.identidad", "src.autorizaciones", "src.configuracion", "src.cumplimiento.politicas", "src.auditoria.motor"}
    adaptadores = {"src.persistencia", "src.seguridad", "src.paginacion", "src.auditoria.rutas", "src.hallazgos.rutas",
                   "src.integraciones.cliente_mcp", "src.integraciones.servidor_mcp", "src.integraciones.cobertura",
                   "src.cumplimiento.recuperacion", "src.hallazgos.gemini", "src.hallazgos.recomendaciones",
                   "fastapi", "psycopg", "httpx", "requests", "urllib", "socket", "subprocess"}
    p2_prohibidas = {"src.auditoria.agente", "src.integraciones.cliente_mcp", "src.integraciones.servidor_mcp",
                     "src.cumplimiento.recuperacion", "src.hallazgos.gemini", "src.hallazgos.recomendaciones",
                     "httpx", "requests", "urllib", "socket", "subprocess"}
    errores = []
    archivos = sorted(Path("src").rglob("*.py"))
    for archivo in archivos:
        partes = archivo.with_suffix("").parts
        modulo = ".".join(partes)
        paquete = ".".join(partes[:-1])
        for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
            for objetivo in dependencias(nodo, paquete):
                motor_dto = modulo == "src.auditoria.motor" and objetivo == "src.integraciones.cobertura.Cobertura"
                prohibida = (coincidencia(objetivo, {"src.api", "src.worker", "tests", "evals"})
                             or (coincidencia(modulo, puras) and coincidencia(objetivo, adaptadores) and not motor_dto)
                             or (modulo == "src.auditoria.reproduccion" and coincidencia(objetivo, p2_prohibidas)))
                if prohibida:
                    errores.append(f"{archivo}:{nodo.lineno} {modulo} -> {objetivo}")
    if errores:
        sys.exit("\n".join(errores))
    print(f"{len(archivos)} módulos Python inspeccionados; sin dependencias estáticas prohibidas")


def contratos(tarea):
    from src.api import crear_app

    esquema = crear_app().openapi()
    for ruta, metodo, codigo in (("/auditorias", "post", "202"), ("/auditorias/{auditoria_id}", "get", "200")):
        if codigo not in esquema["paths"][ruta][metodo]["responses"]:
            sys.exit(f"El contrato OpenAPI {metodo} {ruta} debe incluir {codigo}")
    if tarea == "HD-001":
        from src.identidad.modelo import Identidad

        if tuple(c.name for c in fields(Identidad)) != ("titular_id", "motivo"):
            sys.exit("Identidad debe conservar titular_id y motivo")
        print("OpenAPI conserva POST/202 y GET/200 de auditoría; Identidad conserva titular_id y motivo")
    else:
        from src.configuracion import Categoria

        if {c.value for c in Categoria} != {"EVIDENCIAS", "SNAPSHOTS", "LOGS", "HISTORIAL"}:
            sys.exit("El contrato de configuración cambia categorías de retención")
        print("OpenAPI conserva POST/202 y GET/200 de auditoría; se conservan las cuatro categorías de retención")


if __name__ == "__main__":
    if sys.argv[1] == "arquitectura":
        arquitectura()
    else:
        contratos(sys.argv[2])
