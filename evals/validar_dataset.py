"""Valida la estructura del Golden Dataset. No ejecuta tareas ni verificaciones de aceptación."""

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import re


RAIZ = Path(__file__).resolve().parent.parent
CATEGORIAS = {"regla_negocio", "correccion", "caso_borde", "refactorizacion"}
ORIGENES = {
    "contrato_vigente", "brecha_documentada", "regresion_hipotetica",
    "cobertura_adicional", "comportamiento_a_preservar",
}
ARTEFACTOS = {"patch_pruebas", "patch_codigo_y_pruebas", "patch_refactorizacion_y_pruebas"}
ESTADO_POR_METODO = {"comando": "comando_existente", "asercion": "por_implementar", "rubrica": "revision_por_implementar"}


def exigir(condicion, detalle):
    if not condicion:
        raise ValueError(detalle)


def objeto(valor, campos, etiqueta):
    exigir(isinstance(valor, dict) and set(valor) == set(campos.split()), f"Campos inválidos en {etiqueta}")


def texto(valor, etiqueta):
    exigir(isinstance(valor, str) and bool(valor.strip()), f"Se requiere texto en {etiqueta}")


def lista(valor, etiqueta, minimo=0):
    exigir(isinstance(valor, list) and len(valor) >= minimo, f"Lista inválida en {etiqueta}")


def ruta_local(valor, raiz, referencia):
    texto(valor, "ruta")
    ruta = PurePosixPath(valor)
    exigir(not ruta.is_absolute() and ".." not in ruta.parts and "\\" not in valor and ":" not in valor,
           f"Ruta no relativa al repositorio: {valor}")
    archivo = raiz.joinpath(*ruta.parts).resolve()
    exigir(archivo.is_relative_to(raiz), f"Ruta fuera del repositorio: {valor}")
    exigir(archivo.is_file() if referencia else archivo.parent.is_dir(), f"Ruta inexistente: {valor}")


def validar_tarea(tarea, raiz, ids_tareas, ids_criterios):
    objeto(tarea, "id categoria titulo origen agente referencia_grader", "tarea")
    identificador = tarea["id"]
    texto(identificador, "id")
    exigir(re.fullmatch(r"HD-\d{3}", identificador) and identificador not in ids_tareas, f"ID de tarea inválido o repetido: {identificador}")
    ids_tareas.add(identificador)
    texto(tarea["titulo"], "titulo")
    exigir(tarea["categoria"] in CATEGORIAS, "Categoría desconocida")
    origen = tarea["origen"]
    objeto(origen, "tipo nota requisitos", "origen")
    exigir(origen["tipo"] in ORIGENES, "Origen desconocido")
    texto(origen["nota"], "origen.nota")
    lista(origen["requisitos"], "origen.requisitos")
    for requisito in origen["requisitos"]:
        exigir(isinstance(requisito, str) and re.fullmatch(r"(?:RF|RNF|RN)-\d{2}", requisito), "Referencia de requisito inválida")

    agente = tarea["agente"]
    objeto(agente, "prompt contexto referencias artefacto alcance insumos", "agente")
    texto(agente["prompt"], "agente.prompt")
    texto(agente["contexto"], "agente.contexto")
    exigir(agente["artefacto"] in ARTEFACTOS, "Artefacto desconocido")
    lista(agente["referencias"], "agente.referencias", 1)
    for referencia in agente["referencias"]:
        ruta_local(referencia, raiz, referencia=True)
    alcance = agente["alcance"]
    objeto(alcance, "archivos restricciones", "agente.alcance")
    texto(alcance["restricciones"], "agente.alcance.restricciones")
    lista(alcance["archivos"], "agente.alcance.archivos", 1)
    for archivo in alcance["archivos"]:
        ruta_local(archivo, raiz, referencia=False)

    insumos = set()
    lista(agente["insumos"], "agente.insumos")
    for insumo in agente["insumos"]:
        objeto(insumo, "id estado entrega", "insumo")
        texto(insumo["id"], "insumo.id")
        exigir(insumo["id"] not in insumos and insumo["estado"] == "pendiente", "Insumo repetido o con estado inválido")
        texto(insumo["entrega"], "insumo.entrega")
        insumos.add(insumo["id"])
    if origen["tipo"] == "regresion_hipotetica":
        exigir(bool(insumos), "Una regresión hipotética debe indicar el insumo pendiente")

    grader = tarea["referencia_grader"]
    objeto(grader, "criterios", "referencia_grader")
    lista(grader["criterios"], "criterios", 2)
    for criterio in grader["criterios"]:
        objeto(criterio, "id entrada esperado verificacion", "criterio")
        cid = criterio["id"]
        texto(cid, "criterio.id")
        exigir(re.fullmatch(identificador + r"-C\d{2}", cid) and cid not in ids_criterios, f"ID de criterio inválido o repetido: {cid}")
        ids_criterios.add(cid)
        texto(criterio["entrada"], "criterio.entrada")
        texto(criterio["esperado"], "criterio.esperado")
        metodo = criterio["verificacion"]
        exigir(isinstance(metodo, dict), "Se requiere un método de verificación")
        tipo = metodo.get("metodo")
        campos = "metodo estado procedimiento requiere_insumos"
        objeto(metodo, campos + " comando" if tipo == "comando" else campos, "criterio.verificacion")
        exigir(tipo in ESTADO_POR_METODO and metodo["estado"] == ESTADO_POR_METODO[tipo], "Método o estado incompatible")
        texto(metodo["procedimiento"], "criterio.verificacion.procedimiento")
        lista(metodo["requiere_insumos"], "criterio.verificacion.requiere_insumos")
        exigir(all(isinstance(i, str) and i in insumos for i in metodo["requiere_insumos"]), "Dependencia de insumo no declarada")
        if origen["tipo"] == "regresion_hipotetica":
            exigir(bool(metodo["requiere_insumos"]), "Criterio de regresión sin vínculo a la variante pendiente")
        if tipo == "comando":
            texto(metodo["comando"], "criterio.verificacion.comando")


def pares_sin_duplicados(pares):
    resultado = {}
    for clave, valor in pares:
        exigir(clave not in resultado, f"Clave JSON repetida: {clave}")
        resultado[clave] = valor
    return resultado


def validar(dataset, raiz=RAIZ):
    tareas, criterios = set(), set()
    categorias, metodos = Counter(), Counter()
    pendientes = 0
    with dataset.open(encoding="utf-8") as archivo:
        for numero, linea in enumerate(archivo, 1):
            try:
                tarea = json.loads(linea, object_pairs_hook=pares_sin_duplicados)
                validar_tarea(tarea, raiz, tareas, criterios)
            except (ValueError, TypeError) as error:
                raise ValueError(f"Línea {numero}: {error}") from error
            categorias[tarea["categoria"]] += 1
            pendientes += bool(tarea["agente"]["insumos"])
            for criterio in tarea["referencia_grader"]["criterios"]:
                metodos[criterio["verificacion"]["metodo"]] += 1
    exigir(len(tareas) >= 20 and set(categorias) == CATEGORIAS, "Se requieren al menos 20 tareas y las cuatro categorías")
    return {"tareas": len(tareas), "criterios": len(criterios), "categorias": dict(sorted(categorias.items())),
            "metodos": dict(sorted(metodos.items())), "tareas_con_insumos_pendientes": pendientes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", nargs="?", type=Path, default=RAIZ / "evals" / "golden_dataset.jsonl")
    argumentos = parser.parse_args()
    try:
        print(json.dumps(validar(argumentos.dataset), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Dataset inválido: {error}\n")


if __name__ == "__main__":
    main()
