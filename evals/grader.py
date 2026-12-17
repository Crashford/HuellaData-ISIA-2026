"""Evalúa un patch antes de integrarlo, sobre una copia de una revisión Git."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

from validar_dataset import RAIZ, validar


EVALS = Path(__file__).resolve().parent
DATASET = EVALS / "golden_dataset.jsonl"
UNIDADES = {
    "HD-001": "test_componentes_p1.IdentidadYAutorizacionTests",
    "HD-019": "test_persistencia.RetencionTests",
}
CRITERIOS = {f"{tarea}-C{n:02d}" for tarea in UNIDADES for n in range(1, 4)}
CONTROLES = ("compilacion", "lint", "arquitectura", "unitarias", "esquemas_contratos")


class Bloqueo(RuntimeError):
    pass


class Rechazo(ValueError):
    pass


def proceso(args, *, cwd=RAIZ, tiempo=120, entrada=None):
    try:
        return subprocess.run(args, cwd=cwd, input=entrada, capture_output=True, timeout=tiempo, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Bloqueo(str(error)) from error


def texto(datos):
    return datos.decode("utf-8", errors="replace").strip()


def git(*args, cwd=RAIZ, entrada=None):
    respuesta = proceso(["git", *args], cwd=cwd, entrada=entrada)
    if respuesta.returncode:
        mensaje = texto(respuesta.stderr) or texto(respuesta.stdout)
        if args[0] == "apply":
            raise Rechazo(mensaje)
        raise Bloqueo(mensaje)
    return respuesta.stdout


def alcance(datos, autorizados, candidato):
    metadatos = git("apply", "--numstat", "-z", "-", cwd=candidato, entrada=datos)
    archivos = []
    for linea in metadatos.split(b"\0")[:-1]:
        campos = linea.split(b"\t", 2)
        if len(campos) != 3 or not all(c.isdigit() for c in campos[:2]) or not campos[2]:
            raise Rechazo("El patch debe contener cambios textuales en rutas individuales")
        ruta = texto(campos[2])
        if campos[2] != ruta.encode("utf-8") or ruta not in autorizados:
            raise Rechazo(f"Ruta fuera del alcance: {ruta!r}")
        archivos.append(ruta)
    if not archivos or len(set(archivos)) != len(archivos):
        raise Rechazo("El patch está vacío o declara archivos repetidos")
    resumen = texto(git("apply", "--summary", "-", cwd=candidato, entrada=datos))
    if any(not linea.strip().startswith("create mode 100644 ") for linea in resumen.splitlines()):
        raise Rechazo("No se admiten renombres, copias, bajas o cambios de modo en este piloto")
    git("apply", "--check", "--whitespace=error", "-", cwd=candidato, entrada=datos)
    git("apply", "--whitespace=error", "-", cwd=candidato, entrada=datos)
    return archivos


def catalogo(tareas):
    for tarea in tareas:
        for criterio in tarea["referencia_grader"]["criterios"]:
            identificador = criterio["id"]
            metodo = criterio["verificacion"]
            if identificador in CRITERIOS:
                estado = "ejecutable"
            elif metodo["metodo"] == "rubrica":
                estado = "reservado_rubrica"
            elif metodo["requiere_insumos"]:
                estado = "pendiente_insumo"
            else:
                estado = "pendiente_automatizacion"
            yield {"tarea": tarea["id"], "criterio": identificador, "estado": estado, "metodo_dataset": metodo["metodo"],
                   "comprobacion": "verificadores/piloto.py " + identificador if estado == "ejecutable" else None}


def registrar(filas, nombre, estado, evidencia, comando=None):
    filas.append({"control_o_criterio": nombre, "estado": estado, "evidencia": evidencia, "comando": comando})


def contenedor(imagen, candidato, base):
    return ["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "128", "--memory", "512m", "--cpus", "1",
            "--user", "65534:65534", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=96m",
            "--mount", f"type=bind,source={candidato},target=/candidato,readonly",
            "--mount", f"type=bind,source={base},target=/base,readonly",
            "--mount", f"type=bind,source={EVALS / 'verificadores'},target=/grader,readonly",
            "-e", "PYTHONPATH=/candidato/backend:/candidato/backend/tests", "-e", "PYTHONPYCACHEPREFIX=/tmp/pycache",
            "-e", "GEMINI_API_KEY=", "-e", "GEMINI_MODEL=", imagen]


def control(filas, lanzador, nombre, comando, *, cwd="/candidato/backend", contenedor_requerido=True):
    contenedor_id = f"huelladata-grader-{uuid4().hex}"
    try:
        comando_docker = lanzador[:-1] + ["--name", contenedor_id, "-w", cwd, lanzador[-1], *comando]
        respuesta = proceso(comando_docker, tiempo=60)
        evidencia = "\n".join(filter(None, (texto(respuesta.stdout), texto(respuesta.stderr))))
        if respuesta.returncode in (125, 126, 127, 137) or respuesta.returncode < 0:
            estado = "bloqueado"
        elif respuesta.returncode:
            estado = "rechazado" if contenedor_requerido else "bloqueado"
        else:
            estado = "aprobado"
        registrar(filas, nombre, estado, f"Salida {respuesta.returncode}\n{evidencia}", comando)
    except Bloqueo as error:
        # Si vence el plazo del cliente Docker, retirar únicamente el contenedor de este control.
        try:
            proceso(["docker", "rm", "-f", contenedor_id], tiempo=10)
        except Bloqueo:
            pass
        registrar(filas, nombre, "bloqueado", str(error), comando)


def ejecutar_piloto(reporte, imagen, candidato, base):
    controles, criterios = reporte["controles"], reporte["criterios"]
    tarea = reporte["tarea"]
    lanzador = contenedor(imagen, candidato, base)
    versiones = []
    control(versiones, lanzador, "instrumento", ["python", "-c",
        "import platform, importlib.metadata as m; print(platform.python_version()); "
        "print({p:m.version(p) for p in ('fastapi','psycopg','pydantic','starlette','httpx','ruff')})"],
        contenedor_requerido=False)
    reporte["versiones"]["entorno"] = versiones[0]["evidencia"]
    if versiones[0]["estado"] != "aprobado":
        raise Bloqueo(versiones[0]["evidencia"])
    control(controles, lanzador, "compilacion", ["python", "-m", "compileall", "-q", "src", "tests"])
    if controles[-1]["estado"] != "aprobado":
        return
    python_cambiados = [p.removeprefix("backend/") for p in reporte["archivos"] if p.endswith(".py")]
    control(controles, lanzador, "lint", ["ruff", "check", "--isolated", "--no-cache", "--select", "E9,F63,F7,F82", *python_cambiados])
    control(controles, lanzador, "arquitectura", ["python", "/grader/controles.py", "arquitectura"])
    control(controles, lanzador, "unitarias", ["python", "-m", "unittest", "-v", UNIDADES[tarea]])
    control(controles, lanzador, "esquemas_contratos", ["sh", "-ec", "cd /candidato && python tools/check_specs.py && "
        "python -m unittest discover -s tests -v && cd backend && python /grader/controles.py contratos " + tarea])
    for identificador in sorted(c for c in CRITERIOS if c.startswith(tarea + "-")):
        control(criterios, lanzador, identificador, ["python", "/grader/piloto.py", identificador])


def evaluar(tarea, base_solicitada, artefacto, imagen, origen, plan):
    controles, criterios = [], []
    reporte = {"revision_solicitada": base_solicitada, "revision_base": None, "tarea": tarea["id"],
               "artefacto": {"nombre": artefacto.name, "sha256": None, "origen_declarado": origen},
               "versiones": {"python_anfitrion": platform.python_version()}, "plan": plan,
               "archivos": [], "controles": controles, "criterios": criterios}
    try:
        fuentes = (Path(__file__), EVALS / "verificadores/piloto.py", EVALS / "verificadores/controles.py", DATASET)
        reporte["versiones"]["sha256_instrumento"] = {p.relative_to(EVALS).as_posix(): sha256(p.read_bytes()).hexdigest() for p in fuentes}
        datos = artefacto.read_bytes()
        reporte["artefacto"]["sha256"] = sha256(datos).hexdigest()
        revision = texto(git("rev-parse", "--verify", "--end-of-options", f"{base_solicitada}^{{commit}}"))
        reporte["revision_base"] = revision
        reporte["versiones"]["git"] = texto(git("--version"))
        contenido = git("archive", "--format=zip", revision)
        with TemporaryDirectory(prefix="huelladata-grader-") as temporal:
            raiz = Path(temporal)
            base, candidato = raiz / "base", raiz / "candidato"
            with ZipFile(BytesIO(contenido)) as zip_base:
                zip_base.extractall(base)
                zip_base.extractall(candidato)
            reporte["archivos"] = alcance(datos, tarea["agente"]["alcance"]["archivos"], candidato)
            registrar(controles, "alcance", "aprobado", "Patch textual aplicable solo a " + ", ".join(reporte["archivos"]))
            if tarea["id"] in UNIDADES:
                inspect = proceso(["docker", "image", "inspect", "--format", "{{.Id}}", imagen])
                if inspect.returncode:
                    raise Bloqueo(texto(inspect.stderr))
                reporte["versiones"]["imagen"] = texto(inspect.stdout)
                version_docker = proceso(["docker", "version", "--format", "{{.Server.Version}}"])
                reporte["versiones"]["docker"] = texto(version_docker.stdout) or texto(version_docker.stderr)
                ejecutar_piloto(reporte, reporte["versiones"]["imagen"], candidato, base)
    except Rechazo as error:
        registrar(controles, "alcance", "rechazado", str(error))
    except (Bloqueo, OSError) as error:
        registrar(controles, "instrumento", "bloqueado", str(error))

    realizados = {f["control_o_criterio"] for f in controles}
    for nombre in ("alcance", *CONTROLES):
        if nombre not in realizados:
            registrar(controles, nombre, "bloqueado", "Control requerido no ejecutado en esta corrida")
    evaluados = {f["control_o_criterio"] for f in criterios}
    for item in plan:
        if item["criterio"] not in evaluados:
            estado = "no_aplicable" if item["estado"] == "reservado_rubrica" else "bloqueado"
            registrar(criterios, item["criterio"], estado, item["estado"] + "; sin ejecución del grader determinista")
    estados = {f["estado"] for f in controles + criterios}
    reporte["resultado"] = ("rechazado" if "rechazado" in estados else
                            "bloqueado" if "bloqueado" in estados or "no_aplicable" in estados else "aprobado")
    return reporte


def escribir(reporte, salida):
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "resultado.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    artefacto = reporte["artefacto"]
    partes = [f"# {reporte['tarea']} · {reporte['resultado']}", "", f"- Revisión base `{reporte['revision_base']}`",
              f"- Artefacto `{artefacto['nombre']}` · {artefacto['origen_declarado']} · SHA-256 `{artefacto['sha256']}`",
              "", "## Versiones", "", "```text", json.dumps(reporte["versiones"], ensure_ascii=False, indent=2), "```"]
    for nombre in ("controles", "criterios"):
        partes.extend(("", "## " + nombre.capitalize(), ""))
        for fila in reporte[nombre]:
            partes.extend((f"### {fila['control_o_criterio']} · {fila['estado']}", "", "```text"))
            if fila["comando"]:
                partes.append(" ".join(fila["comando"]))
            partes.extend((fila["evidencia"].replace("```", "'''"), "```", ""))
    (salida / "resultado.md").write_text("\n".join(partes).rstrip() + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogo", action="store_true")
    parser.add_argument("--base")
    parser.add_argument("--tarea")
    parser.add_argument("--artefacto", type=Path)
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--imagen", default="huelladata-grader:e3")
    parser.add_argument("--origen", choices=("candidato", "calibracion"), default="candidato")
    args = parser.parse_args()
    validar(DATASET)
    with DATASET.open(encoding="utf-8") as archivo:
        tareas = {tarea["id"]: tarea for tarea in (json.loads(linea) for linea in archivo)}
    if args.catalogo:
        print(json.dumps(list(catalogo(tareas.values())), ensure_ascii=False, indent=2))
        return
    if args.tarea not in tareas or not all((args.base, args.artefacto, args.salida)):
        parser.error("Se requieren --base, --tarea (ID del dataset), --artefacto y --salida")
    tarea = tareas[args.tarea]
    reporte = evaluar(tarea, args.base, args.artefacto.resolve(), args.imagen, args.origen, list(catalogo([tarea])))
    escribir(reporte, args.salida)
    print(f"{args.tarea}: {reporte['resultado']} · {args.salida / 'resultado.json'}")
    raise SystemExit({"aprobado": 0, "rechazado": 1, "bloqueado": 2}[reporte["resultado"]])


if __name__ == "__main__":
    main()
