# Paso 6 · Calibración del grader determinista

Revisión base `ae67774acb6a74f43df4fac5892518446cd7313e` de `entregable-3`. Las referencias son patches preparados para comprobar el grader. Los resultados corresponden a calibración y se conservan separados de los candidatos que entreguen agentes evaluados.

| Referencia | Tarea | Alcance | Compilación | Lint | Arquitectura | Unitarias | Esquemas y contratos | Criterios | Resultado |
|---|---|---|---|---|---|---|---|---|---|
| `hd-001-con-asserts.patch` | HD-001 | Aprobado | Aprobada | Aprobado | Aprobada | Aprobadas | Aprobados | C01–C03 aprobados | [Aprobado](hd-001-con-asserts/resultado.md) · [JSON](hd-001-con-asserts/resultado.json) |
| `hd-001-asserts-irrelevantes.patch` | HD-001 | Aprobado | Aprobada | Aprobado | Aprobada | Aprobadas | Aprobados | C01–C03 rechazados | [Rechazado](hd-001-asserts-irrelevantes/resultado.md) · [JSON](hd-001-asserts-irrelevantes/resultado.json) |
| `hd-019-refactor.patch` | HD-019 | Aprobado | Aprobada | Aprobado | Aprobada | Aprobadas | Aprobados | C01–C03 aprobados | [Aprobado](hd-019-refactor/resultado.md) · [JSON](hd-019-refactor/resultado.json) |

La referencia débil comprueba `assertIsNotNone(resultado)`. Sus tres pruebas pasan en la copia correcta. Los controles del grader devuelven otro objeto `Identidad` en el duplicado, el conflicto y el identificador vacío. En cada criterio se activó el control y las pruebas candidatas registraron **cero aserciones fallidas**. La referencia fuerte, en cambio, detectó cada control por una aserción fallida. Las unitarias y el oráculo de criterios tienen resultados independientes en el reporte.

**Resultado del piloto:** 2 referencias aprobadas de 3, 1 rechazada y 0 bloqueadas. Este denominador incluye únicamente las tres referencias de calibración del cuadro. El catálogo identifica 6 criterios ejecutables, 29 pendientes de automatización, 8 pendientes de insumo y 4 reservados a rúbrica. [Catálogo JSON](catalogo.json)

## Controles adicionales de las puertas de evaluación

| Control | Resultado |
|---|---|
| Presentar el patch HD-001 en HD-019 | [Rechazado](control-fuera-de-alcance/resultado.md) · [JSON](control-fuera-de-alcance/resultado.json). `backend/tests/test_componentes_p1.py` queda fuera del alcance y los demás controles no se ejecutan. |
| Presentar un patch permitido por alcance en HD-017, sin controles de piloto | [Bloqueado](control-no-automatizado/resultado.md) · [JSON](control-no-automatizado/resultado.json). Los controles requeridos figuran bloqueados y el criterio reservado a la rúbrica figura como no aplicable al grader determinista. |

También se verificó el control estático de arquitectura con un árbol temporal. `from .. import persistencia` introducido en el módulo de identidad se detectó como dependencia prohibida y el control positivo con `unicodedata` pasó. Se cotejaron los cinco reportes JSON, la revisión base, las huellas de los patches e instrumento y los estados de las aserciones irrelevantes. La advertencia deprecada de `httpx` emitida por Starlette aparece en la evidencia de unittest. No afectó la ejecución.

## Comandos del piloto

Desde la raíz, con PowerShell y el motor Docker Linux en ejecución:

```powershell
docker build -f evals/Dockerfile.grader -t huelladata-grader:e3 evals
python evals/validar_dataset.py
python evals/grader.py --catalogo

$casos = @(
  @{ tarea = 'HD-001'; patch = 'hd-001-con-asserts'; destino = 'hd-001-con-asserts'; codigo = 0 }
  @{ tarea = 'HD-001'; patch = 'hd-001-asserts-irrelevantes'; destino = 'hd-001-asserts-irrelevantes'; codigo = 1 }
  @{ tarea = 'HD-019'; patch = 'hd-019-refactor'; destino = 'hd-019-refactor'; codigo = 0 }
  @{ tarea = 'HD-017'; patch = 'hd-001-con-asserts'; destino = 'control-no-automatizado'; codigo = 2 }
  @{ tarea = 'HD-019'; patch = 'hd-001-con-asserts'; destino = 'control-fuera-de-alcance'; codigo = 1 }
)
foreach ($caso in $casos) {
  python evals/grader.py --base ae67774 --tarea $caso.tarea `
    --artefacto "evals/calibracion/$($caso.patch).patch" --origen calibracion `
    --salida "evals/reportes/repeticion/$($caso.destino)"
  if ($LASTEXITCODE -ne $caso.codigo) { throw "Resultado inesperado para $($caso.destino)" }
}
```
