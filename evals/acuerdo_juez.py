"""Prepara la revisión ciega y calcula acuerdo entre el modelo real y el equipo."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from juez import EVALS, RUBRICA_RUTA, aplica, cargar_tareas, leer_rubrica, veredicto


CALIBRACION = EVALS / "calibracion"
META = ("muestra", "tarea", "revision_base", "artefacto_sha256", "rubrica", "rubrica_sha256", "tipo_artefacto")
HUMANO = ("estado", "tipo_revision", "revisor", "fecha", "resolucion")


def manifiesto(rubrica):
    datos = json.loads((CALIBRACION / "muestra_juez.json").read_text(encoding="utf-8"))
    huella = sha256(RUBRICA_RUTA.read_bytes()).hexdigest()
    tareas = cargar_tareas()
    for elemento in datos["muestras"]:
        archivo = CALIBRACION / elemento["patch"]
        fila = {k: elemento[k] for k in ("muestra", "tarea")}
        yield {**fila, "revision_base": datos["revision_base"], "artefacto_sha256": sha256(archivo.read_bytes()).hexdigest(),
               "rubrica": rubrica["version"], "rubrica_sha256": huella,
               "tipo_artefacto": tareas[fila["tarea"]]["agente"]["artefacto"]}, archivo


def preparar(destino, rubrica):
    destino.mkdir(parents=True, exist_ok=False)
    criterios = [c["id"] for c in rubrica["criterios"]]
    columnas = [columna for c in criterios for columna in (c, f"evidencia_{c}")]
    tareas = cargar_tareas()
    copyfile(RUBRICA_RUTA, destino / RUBRICA_RUTA.name)
    with (destino / "hoja.csv").open("x", encoding="utf-8", newline="") as archivo:
        hoja = csv.DictWriter(archivo, fieldnames=[*META, *HUMANO, *columnas], lineterminator="\n")
        hoja.writeheader()
        for metadatos, patch in manifiesto(rubrica):
            muestra = metadatos["muestra"]
            copyfile(patch, destino / f"{muestra}.patch")
            tarea = tareas[metadatos["tarea"]]
            (destino / f"{muestra}.tarea.json").write_text(json.dumps(
                {"id": tarea["id"], "titulo": tarea["titulo"], **tarea["agente"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            hoja.writerow(metadatos)
    (destino / "INSTRUCCIONES.md").write_text(
        "# Revisión ciega de HuellaData\n\nRevisar los patches y sus tareas de la revisión indicada. "
        "Consultar el código en esa revisión y usar la rúbrica adjunta. Cada persona guarda una copia de hoja.csv. "
        "Rellenar estado=real, tipo_revision=individual, revisor y fecha ISO con zona horaria. "
        "Puntuar 0–3 o NA y colocar en evidencia_ID una justificación con ruta y línea. "
        "Las filas vacías quedan pendientes. Entregar la hoja antes de consultar resultados automáticos.\n\n"
        "Si hay diferencias entre personas, conservar sus revisiones y agregar una fila tipo_revision=consenso "
        "con quién moderó, fecha, puntajes acordados y explicación en resolucion.\n", encoding="utf-8")


def leer_humanos(archivos, muestras, rubrica):
    grupos = defaultdict(list)
    criterios = [c["id"] for c in rubrica["criterios"]]
    for ruta in archivos:
        with ruta.open(encoding="utf-8-sig", newline="") as archivo:
            for linea, fila in enumerate(csv.DictReader(archivo), 2):
                editables = (*HUMANO, *criterios, *(f"evidencia_{c}" for c in criterios))
                if not any(fila.get(k) for k in editables):
                    continue
                muestra = fila.get("muestra")
                try:
                    meta = muestras[muestra]
                    if any(fila.get(k) != meta[k] for k in META):
                        raise ValueError("Identidad de muestra, rúbrica o huella distinta")
                    fecha = datetime.fromisoformat(fila["fecha"])
                    if (fila["estado"] != "real" or not fila["revisor"].strip() or fecha.utcoffset() is None
                            or fila["tipo_revision"] not in {"individual", "consenso"}):
                        raise ValueError("Se requiere una revisión real con persona, tipo y fecha con zona")
                    aplicables = aplica(rubrica, meta["tipo_artefacto"])
                    puntajes = {}
                    for c in criterios:
                        valor = fila[c].strip()
                        if valor not in ({"0", "1", "2", "3"} if aplicables[c] else {"NA"}) or not fila[f"evidencia_{c}"].strip():
                            raise ValueError(f"Puntaje o evidencia inválida en {c}")
                        puntajes[c] = int(valor) if aplicables[c] else None
                    grupos[muestra].append({**{k: fila[k] for k in HUMANO}, "puntajes": puntajes})
                except (KeyError, ValueError, TypeError, AttributeError) as error:
                    raise ValueError(f"{ruta.name}, fila {linea}: {error}") from error
    return grupos


def resolver_humanos(filas):
    individuales = [f for f in filas if f["tipo_revision"] == "individual"]
    consensos = [f for f in filas if f["tipo_revision"] == "consenso"]
    revisores = {f["revisor"].strip().casefold() for f in individuales}
    if len(revisores) != len(individuales) or len(consensos) > 1:
        raise ValueError("Revisión individual repetida o más de un consenso para una muestra")
    if not individuales:
        return None, "sin_revision_individual"
    primero = individuales[0]["puntajes"]
    if all(f["puntajes"] == primero for f in individuales):
        if consensos and consensos[0]["puntajes"] != primero:
            raise ValueError("El consenso contradice las revisiones individuales coincidentes")
        return primero, "individual" if len(individuales) == 1 else "coincidencia_humana"
    if consensos and consensos[0]["resolucion"].strip():
        return consensos[0]["puntajes"], "consenso_documentado"
    return None, "desacuerdo_humano_pendiente"


def leer_modelos(archivos, muestras, rubrica):
    modelos = {}
    for ruta in archivos:
        r = json.loads(ruta.read_text(encoding="utf-8"))
        if r.get("modo") != "real" or r.get("estado") != "evaluado" or not r.get("llamada_intentada"):
            continue
        identidad = (r["tarea"], r["revision_base"], r["artefacto"]["sha256"], r["rubrica"], r["rubrica_sha256"], r["tipo_artefacto"])
        for muestra, meta in muestras.items():
            clave = tuple(meta[k] for k in META[1:])
            if identidad != clave:
                continue
            if muestra in modelos:
                raise ValueError(f"Seleccionar un solo reporte del modelo para {muestra}")
            puntajes = {c["id"]: c["puntaje"] for c in r["criterios"]}
            aplicables = aplica(rubrica, meta["tipo_artefacto"])
            if (puntajes.keys() != aplicables.keys() or len(r["criterios"]) != len(puntajes)
                    or any((type(v) is not int or not 0 <= v <= 3) if aplicables[k] else v is not None for k, v in puntajes.items())
                    or r["veredicto"] != veredicto(rubrica, puntajes) or r.get("proveedor") != "gemini" or not r.get("modelo")):
                raise ValueError(f"Reporte del modelo inválido para {muestra}")
            modelos[muestra] = {"puntajes": puntajes, "reporte": ruta.name, "modelo": r["modelo"],
                                "veredicto": r["veredicto"], "determinista": r.get("determinista")}
    return modelos


def fraccion(coinciden, denominador):
    return {"coinciden": coinciden, "denominador": denominador, "proporcion": coinciden / denominador if denominador else None}


def calcular(humanos, modelos, muestras, rubrica):
    pares = []
    estados = {}
    for muestra in muestras:
        revisiones = humanos.get(muestra, [])
        puntajes, estado = resolver_humanos(revisiones)
        modelo = modelos.get(muestra)
        estados[muestra] = {"revision_humana": estado, "modelo_real_valido": modelo is not None,
                            "registro_humano": [{k: f[k] for k in ("revisor", "fecha", "tipo_revision", "resolucion")} for f in revisiones]}
        if puntajes is not None and modelo is not None:
            pares.append({"muestra": muestra, "humano": puntajes, "veredicto_humano": veredicto(rubrica, puntajes), "modelo": modelo})
    criterios = {}
    for c in rubrica["criterios"]:
        cid = c["id"]
        valores = [(p["humano"][cid], p["modelo"]["puntajes"][cid]) for p in pares]
        aplicables = [(a, b) for a, b in valores if a is not None and b is not None]
        criterios[cid] = {**fraccion(sum(a == b for a, b in aplicables), len(aplicables)),
                         "no_aplica_ambos": sum(a is None and b is None for a, b in valores),
                         "no_aplica_solo_uno": sum((a is None) != (b is None) for a, b in valores)}
    return {"estado": "calculado" if pares else "pendiente", "rubrica": rubrica["version"],
            "muestras_planificadas": len(muestras), "reportes_modelo_reales_validos": len(modelos),
            "muestras_con_revision_individual": sum(any(f["tipo_revision"] == "individual" for f in filas) for filas in humanos.values()),
            "pares_evaluables": len(pares), "veredicto": fraccion(sum(p["veredicto_humano"] == p["modelo"]["veredicto"] for p in pares), len(pares)),
            "criterios": criterios, "estados_por_muestra": estados, "pares": pares}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    preparar_cmd = comandos.add_parser("preparar")
    preparar_cmd.add_argument("--salida", required=True, type=Path)
    calcular_cmd = comandos.add_parser("calcular")
    calcular_cmd.add_argument("--hoja", required=True, nargs="+", type=Path)
    calcular_cmd.add_argument("--modelo", nargs="*", type=Path, default=[])
    calcular_cmd.add_argument("--salida", required=True, type=Path)
    args = parser.parse_args()
    rubrica = leer_rubrica()
    try:
        if args.comando == "preparar":
            preparar(args.salida, rubrica)
            return
        muestras = {m["muestra"]: m for m, _ in manifiesto(rubrica)}
        resultado = calcular(leer_humanos(args.hoja, muestras, rubrica), leer_modelos(args.modelo, muestras, rubrica), muestras, rubrica)
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Acuerdo {resultado['estado']}, pares evaluables: {resultado['pares_evaluables']}")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"No se pudo preparar o calcular el acuerdo: {error}\n")


if __name__ == "__main__":
    main()
