---
name: disenar-pruebas-casos-borde
description: Diseña y revisa pruebas de casos borde a partir de requisitos y contratos. Comprueba que cada aserción detecte una salida incorrecta con un control sintético, como en HD-001 de HuellaData.
---

# Diseñar pruebas de casos borde

## Cuándo usarla e insumos

Úsala al añadir una prueba de regresión, revisar un patch de pruebas o evaluar una aserción que podría pasar con resultados incorrectos. Reúne el requisito o contrato con su ID, la revisión base, el patch y su alcance autorizado, los fixtures y la forma de ejecutar la prueba. Consulta el Golden Dataset cuando haya una tarea asociada.

## Pasos

1. Extrae del contrato las precondiciones, el caso válido, los límites y la salida observable. Separa las entradas que cambian el resultado de las que deben conservarlo. Considera normalización, duplicados, conflictos, orden, entradas vacías y aislamiento solo si afectan ese contrato.
2. Deriva la expectativa a partir del contrato y de los datos sintéticos de entrada. Fija valores, motivos y referencias antes de ejecutar. En listas, coteja contenido, multiplicidad u orden cuando el contrato los exija. Evita construir la expectativa copiando campos de la respuesta, invocando la misma lógica bajo prueba o sustituyendo la lógica que quieres validar por un doble.
3. Ejecuta el caso sobre el comportamiento correcto. Para comprobar la aserción, introduce en un entorno aislado un resultado sintético incorrecto que conserve la forma del dato. Usa un control ya disponible cuando exista. Verifica que el control se activó y que la prueba falló en la aserción esperada. Una excepción de preparación, un control sin activar o una prueba omitida dejan la detección pendiente.
4. Registra por criterio la entrada, la expectativa y su fuente, la ruta y el nombre de la prueba, el resultado normal y el resultado con el control. Indica revisión, comando y cualquier omisión. Si solo haces una revisión de escritorio, cita las ejecuciones previas con su procedencia.

## Ejemplo · HD-001

RN-01 exige una identidad inequívoca. HD-001 fija el ámbito de organización y fuente, la normalización y las expectativas de cada caso. [RN-01](../../docs/specs/reglas.md#L5) · [Golden Dataset](../../evals/golden_dataset.jsonl) · [Modelo de identidad](../../backend/src/identidad/modelo.py)

| Criterio | Entrada sintética | Expectativa independiente |
| --- | --- | --- |
| HD-001-C01 | Variantes Unicode de la misma clave para T1 y vínculos de otra organización o fuente | `Identidad("T1")` |
| HD-001-C02 | Misma clave normalizada para T1 y T2, en ambos órdenes | `Identidad(None, "IDENTIDAD_AMBIGUA")` |
| HD-001-C03 | Identificador compuesto solo por espacios, con un vínculo válido presente | `Identidad(None, "IDENTIDAD_NO_CONFIRMADA")` |

`assertIsNotNone(resultado)` pasa si el retorno es `Identidad("T2")` cuando se esperaba T1, y también si una identidad ambigua recibe indebidamente un titular. En ambos casos el objeto existe y la aserción deja sin comprobar su contenido. La referencia exacta compara el objeto completo, incluidos titular y motivo. Los controles del piloto mantuvieron el tipo de retorno y cambiaron el titular o el motivo, entre otras variantes. Las comprobaciones de C01–C03 rechazaron la referencia débil y aprobaron la exacta. [Patch débil](../../evals/calibracion/hd-001-asserts-irrelevantes.patch) · [Patch exacto](../../evals/calibracion/hd-001-con-asserts.patch) · [Verificador](../../evals/verificadores/piloto.py#L43) · [Resultados](../../evals/reportes/paso-6/README.md)
