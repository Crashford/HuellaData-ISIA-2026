"""Oráculos del piloto. Se ejecutan dentro del contenedor y leen el árbol candidato."""

import ast
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ARCHIVO_IDENTIDAD = "test_componentes_p1.py"


def exigir(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)


def metodos(ruta):
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    return {f"{clase.name}.{metodo.name}": ast.dump(metodo)
            for clase in arbol.body if isinstance(clase, ast.ClassDef)
            for metodo in clase.body if isinstance(metodo, ast.FunctionDef) and metodo.name.startswith("test_")}


def casos_identidad():
    base = metodos(Path("/base/backend/tests") / ARCHIVO_IDENTIDAD)
    candidato = metodos(Path("tests") / ARCHIVO_IDENTIDAD)
    nuevos = [f"test_componentes_p1.{nombre}" for nombre, cuerpo in candidato.items() if base.get(nombre) != cuerpo]
    exigir(nuevos, "El patch no añadió ni modificó métodos de prueba en test_componentes_p1.py")
    return nuevos


def ejecutar_casos(nombres):
    salida = io.StringIO()
    with redirect_stdout(salida), redirect_stderr(salida):
        suite = unittest.defaultTestLoader.loadTestsFromNames(nombres)
        resultado = unittest.TextTestRunner(stream=salida, verbosity=2).run(suite)
    return resultado, salida.getvalue()


def control_identidad(criterio):
    from src.identidad import modelo
    import test_componentes_p1 as modulo_pruebas

    correcto = modelo.correlacionar
    normalizar = modelo.normalizar_identificador
    vinculo = modelo.VinculoOrigen
    internas = (vinculo("ORG-A", "crm", " ＡＢＣ-1 ", "T1"), vinculo("ORG-A", "crm", "abc-1", "T1"))
    externas = (vinculo("ORG-B", "crm", "abc-1", "T3"), vinculo("ORG-A", "documental", "abc-1", "T4"))
    conflicto = (*internas, vinculo("ORG-A", "crm", " abc-1 ", "T2"))
    identidad = modelo.Identidad
    if criterio == "HD-001-C01":
        oraculos = [(internas + externas, "ABC-1", identidad("T1"))]
        controles = ("duplicado", "organizacion", "fuente", "titular_distinto", "motivo_con_titular")
    elif criterio == "HD-001-C02":
        oraculos = [(orden, "ABC-1", identidad(None, "IDENTIDAD_AMBIGUA"))
                    for orden in (conflicto, conflicto[::-1])]
        controles = ("T1_primero", "T2_primero", "T1_primero_otro_motivo", "T2_primero_otro_motivo")
    else:
        oraculos = [(internas, "   ", identidad(None, "IDENTIDAD_NO_CONFIRMADA"))]
        controles = ("vacio", "vacio_atribuido")
    for vinculos, clave, esperado in oraculos:
        exigir(correcto("ORG-A", "crm", clave, vinculos) == esperado, "El comportamiento de referencia es incorrecto")

    nombres = casos_identidad()
    normal, evidencia = ejecutar_casos(nombres)
    exigir(normal.wasSuccessful() and normal.testsRun >= len(nombres) and not normal.skipped and not normal.expectedFailures and not normal.unexpectedSuccesses,
           f"Las pruebas candidatas deben pasar sobre el comportamiento correcto\n{evidencia}")
    print(f"Comportamiento correcto: {normal.testsRun} pruebas candidatas aprobadas")
    for control in controles:
        activaciones = 0

        def alternativo(org_id, fuente_id, id_externo, vinculos):
            nonlocal activaciones
            resultado = correcto(org_id, fuente_id, id_externo, vinculos)
            clave = normalizar(id_externo)
            compatibles = [v for v in vinculos if normalizar(v.id_externo) == clave]
            locales = [v for v in compatibles if (v.org_id, v.fuente_id) == (org_id, fuente_id)]
            titulares = [v.titular_id for v in locales]
            variantes = {v.id_externo for v in locales}
            unico = clave == "abc-1" and set(titulares) == {"T1"} and {" ＡＢＣ-1 ", "abc-1"} <= variantes
            ambiguo = clave == "abc-1" and set(titulares) == {"T1", "T2"}
            vacio = not clave and bool(id_externo) and bool(vinculos)
            condiciones = {
                "duplicado": unico,
                "organizacion": unico and any(v.org_id != org_id and v.fuente_id == fuente_id for v in compatibles),
                "fuente": unico and any(v.org_id == org_id and v.fuente_id != fuente_id for v in compatibles),
                "titular_distinto": unico,
                "motivo_con_titular": unico,
                "T1_primero": ambiguo and titulares[0] == "T1",
                "T2_primero": ambiguo and titulares[0] == "T2",
                "T1_primero_otro_motivo": ambiguo and titulares[0] == "T1",
                "T2_primero_otro_motivo": ambiguo and titulares[0] == "T2",
                "vacio": vacio,
                "vacio_atribuido": vacio,
            }
            if not condiciones[control]:
                return resultado
            activaciones += 1
            resultados_alternativos = {
                "titular_distinto": identidad("T-INCORRECTO"),
                "motivo_con_titular": identidad("T1", "IDENTIDAD_AMBIGUA"),
                "T1_primero": identidad("T1"),
                "T2_primero": identidad("T2"),
                "T1_primero_otro_motivo": identidad(None, "IDENTIDAD_NO_CONFIRMADA"),
                "T2_primero_otro_motivo": identidad(None, "IDENTIDAD_NO_CONFIRMADA"),
                "vacio_atribuido": identidad("T-INCORRECTO", "IDENTIDAD_NO_CONFIRMADA"),
            }
            return resultados_alternativos.get(control, identidad(None, "IDENTIDAD_AMBIGUA"))

        with patch.object(modelo, "correlacionar", alternativo), patch.object(modulo_pruebas, "correlacionar", alternativo, create=True):
            modificado, detalle = ejecutar_casos(nombres)
        if not activaciones or not modificado.failures or modificado.errors or modificado.testsRun != normal.testsRun:
            print(f"RECHAZO {control}: activaciones={activaciones}, aserciones fallidas={len(modificado.failures)}, errores={len(modificado.errors)}")
            if modificado.errors:
                print(detalle)
            raise AssertionError("Las pruebas candidatas no detectaron el resultado incorrecto del control")
        print(f"Detectado {control}: activaciones={activaciones}, aserciones fallidas={len(modificado.failures)}; {modificado.failures[0][0]}")


def control_retencion(criterio):
    from src.configuracion import Categoria, PlazoPendiente, Retencion

    if criterio == "HD-019-C01":
        origen = datetime(2026, 1, 1, tzinfo=UTC)
        limite = origen + timedelta(days=30)
        politica = Retencion.desde_entorno({"HUELLADATA_RETENCION_LOGS_DIAS": "30", "HUELLADATA_RETENCION_SNAPSHOTS_DIAS": " "},
                                          reloj=lambda: limite)
        exigir(politica.vencimiento(Categoria.LOGS, origen) == limite and politica.vencido(Categoria.LOGS, origen), "LOGS no vence exactamente en el límite UTC")
        with unittest.TestCase().assertRaises(PlazoPendiente):
            politica.vencimiento(Categoria.SNAPSHOTS, origen)
        print("LOGS vence a 30 días en UTC; SNAPSHOTS en blanco lanza PlazoPendiente")
    elif criterio == "HD-019-C02":
        variable = "HUELLADATA_RETENCION_LOGS_DIAS"
        for entrada in ("0", "-1", "abc"):
            with unittest.TestCase().assertRaises(ValueError) as error:
                Retencion.desde_entorno({variable: entrada})
            exigir(variable in str(error.exception), "El error no identifica la variable de entorno")
        print("0, -1 y abc producen ValueError con el nombre de la variable")
    else:
        estructura_retencion(Retencion)


def estructura_retencion(retencion):
    from src import configuracion

    arbol = ast.parse(Path("src/configuracion.py").read_text(encoding="utf-8"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "Retencion")
    desde = next(n for n in clase.body if isinstance(n, ast.FunctionDef) and n.name == "desde_entorno")
    invocados = {n.func.id for n in ast.walk(desde) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    helpers = [n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name in invocados
               and any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == "int" for c in ast.walk(n))]
    exigir(len(helpers) == 1 and "int" not in invocados, "Debe haber una conversión definida en una función de módulo y delegada por desde_entorno")
    helper, = helpers
    nombres = {n.id for n in ast.walk(helper) if isinstance(n, ast.Name)}
    atributos = {n.attr for n in ast.walk(helper) if isinstance(n, ast.Attribute)}
    exigir(not ({"environ", "os", "reloj", "ahora_utc", "datetime", "time", "Retencion"} & nombres)
           and not ({"now", "getenv", "environ"} & atributos), "La función de conversión lee entorno o reloj")
    original = getattr(configuracion, helper.name)
    with patch.object(configuracion, helper.name, wraps=original) as observar:
        retencion.desde_entorno({"HUELLADATA_RETENCION_LOGS_DIAS": "30", "HUELLADATA_RETENCION_EVIDENCIAS_DIAS": "9"})
    entradas = [v for llamada in observar.call_args_list for v in (*llamada.args, *llamada.kwargs.values())]
    exigir("30" in entradas and "9" in entradas, "LOGS y EVIDENCIAS deben pasar su valor al mismo helper")
    print(f"Conversión delegada en {helper.name}, reutilizada por LOGS y EVIDENCIAS; sin lectura directa de entorno o reloj")


if __name__ == "__main__":
    criterio = sys.argv[1]
    try:
        (control_identidad if criterio.startswith("HD-001-") else control_retencion)(criterio)
    except AssertionError as error:
        sys.exit(str(error))
