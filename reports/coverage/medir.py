"""Ejecuta la suite instrumentada dentro del contenedor de backend."""

from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from coverage import CoverageData, __version__ as version_coverage
import httpx

salida = Path("/evidencia")
print(f"Python {sys.version.split()[0]}, Coverage.py {version_coverage}, HTTPX {httpx.__version__}")
with TemporaryDirectory() as work:
    archivo = Path(work) / ".coverage"
    entorno = dict(os.environ, COVERAGE_FILE=str(archivo), COVERAGE_RCFILE="/instrumento/coverage.ini")

    def ejecutar(*argumentos, log=None):
        comando = (sys.executable, "-m", "coverage", *argumentos)
        resultado = subprocess.run(comando, env=entorno, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(resultado.stdout, end="")
        if log:
            (salida / log).write_text(resultado.stdout, encoding="utf-8")
        return resultado.returncode

    pruebas = ejecutar("run", "-m", "unittest", "discover", "-s", "tests", "-v", log="backend-unittest.txt")
    modulos = ("src/worker.py", "src/integraciones/servidor_mcp.py")
    archivos = list(Path(work).glob(".coverage.*"))
    conteos = Counter()
    for fragmento in archivos:
        datos = CoverageData(basename=str(fragmento))
        datos.read()
        for modulo in modulos:
            if any(ruta.endswith("/" + modulo) and datos.lines(ruta) for ruta in datos.measured_files()):
                conteos[modulo] += 1
    evidencia = {
        "coverage": version_coverage,
        "python": sys.version.split()[0],
        "httpx": httpx.__version__,
        "fragmentos_antes_de_combinar": len(archivos),
        "fragmentos_con_lineas_ejecutadas": {modulo: conteos[modulo] for modulo in modulos},
        "salida_suite": pruebas,
    }
    (salida / "instrumentacion.json").write_text(json.dumps(evidencia, indent=2) + "\n", encoding="utf-8")
    for comando in (
        ("combine",),
        ("json", "-o", str(salida / "coverage.json")),
        ("report", "--precision=2"),
    ):
        log = "coverage.txt" if comando[0] == "report" else None
        if ejecutar(*comando, log=log):
            raise SystemExit(1)
    if not all(conteos[m] for m in modulos):
        raise SystemExit("Falta evidencia de cobertura para worker o servidor MCP.")
    raise SystemExit(pruebas)
