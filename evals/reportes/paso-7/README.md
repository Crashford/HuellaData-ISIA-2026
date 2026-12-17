# Paso 7 · Piloto del juez por rúbrica

**Fecha local** — 2026-12-16, Bogotá. **Revisión base** — `ae67774acb6a74f43df4fac5892518446cd7313e`. **Rúbrica** — `1.0.0`. **Proveedor y modelo de la corrida final** — Gemini, `gemini-3.5-flash-lite` solicitado y reportado por el proveedor.

## Llamadas reales al modelo

| Muestra | Referencia de calibración | CAL · LEG · BOR · ASE | Determinista | Juez Gemini | Comparación |
|---|---|---|---|---|---|
| M01 | HD-001 · Aserciones exactas | NA · 2 · 2 · 2 | Aprobado | [Aprobado](real/m01.json) | Coinciden |
| M02 | HD-001 · Aserciones irrelevantes | NA · 2 · 1 · 0 | Rechazado | [Rechazado](real/m02.json) | Coinciden |
| M03 | HD-019 · Refactor de retención | 2 · 2 · 2 · 2 | Aprobado | [Aprobado](real/m03.json) | Coinciden |

En M02, el juez citó las tres llamadas a `assertIsNotNone(resultado)` para asignar `ASE = 0`. El grader determinista había comprobado que esas pruebas pasaban aun con resultados incorrectos. Para `BOR`, el juez también afirmó que faltaban entradas específicas para separar duplicados de conflictos. Las dos referencias HD-001 tienen los mismos datos de entrada y cambian las aserciones. El equipo puede revisar esa justificación al calibrar la distinción entre cobertura de entradas y capacidad de detección. La validación local garantiza que cada cita se localiza en una línea autorizada. Su pertinencia semántica sigue sujeta a revisión.

Hubo dos iteraciones anteriores sin veredicto. En la [primera](real-intento1/), las salidas disponibles incumplieron la aplicabilidad de un criterio o la localización de una cita. La [segunda](real-intento2/) pidió anclas libres y rechazó las tres salidas porque no pudo resolver todas las referencias. La corrida final restringió el esquema a anclas enumeradas que corresponden a líneas del material enviado. Los tres reportes finales conservan la huella del patch, el modelo, justificaciones y citas resueltas localmente. Las corridas anteriores se preservan sin puntuaciones validadas.

## Controles locales

`python -m unittest discover -s evals -p test_juez.py -v` completó **9 pruebas**. Se verificó la validación de puntajes y claves JSON, criterios omitidos, aplicabilidad y anclas inventadas, el rechazo de una aserción irrelevante, el manejo de un error HTTP sintético, la exclusión de simulaciones y el cálculo de acuerdo con datos unitarios.

| Respuesta preparada | Resultado local |
|---|---|
| [M01](simulado/m01.json), [M02](simulado/m02.json), [M03](simulado/m03.json) | Tres estructuras válidas con veredictos simulados de aprobado, rechazado y aprobado. |
| [Criterios faltantes](simulado/incompleta.json) | `respuesta_incompleta`, sin veredicto. |
| [Ancla inventada](simulado/ancla_inexistente.json) | `respuesta_invalida`, sin veredicto. |

## Calibración humana

[Hoja ciega](../../calibracion_humana/hoja.csv) y [paquete sin resultados automáticos](../../calibracion_humana/). [Reporte de acuerdo](acuerdo.json). La muestra prevista es de 3 artefactos. Hay 3 reportes de Gemini válidos y 0 revisiones humanas, por lo que el denominador de acuerdo humano–modelo es cero y no se calculó proporción. Los tres veredictos deterministas coinciden con los del juez en este piloto. Esa comparación no sustituye la calibración humana.
