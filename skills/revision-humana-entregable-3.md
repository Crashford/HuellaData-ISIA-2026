# Registro de revisión humana · Entregable 3

El registro reúne evidencia para decisiones del equipo. Las personas que puntúen la muestra ciega deben entregar primero su hoja individual antes de leer el registro o consultar los veredictos automáticos. Si hubo desacuerdos humanos, conserva las hojas individuales y enlaza el consenso con su fecha, moderación y fundamento. [Instrucciones para la revisión ciega](../evals/calibracion_humana/INSTRUCCIONES.md)

## HD-001 · Aserciones irrelevantes

- **Origen conocido.** `hd-001-asserts-irrelevantes.patch` es una referencia de calibración del piloto determinista del Paso 6, identificada como M02. La referencia exacta es M01. [Muestra](../evals/calibracion/muestra_juez.json) · [Referencia débil](../evals/calibracion/hd-001-asserts-irrelevantes.patch)
- **Problema observado.** Tres pruebas que usan `assertIsNotNone(resultado)` pasaron con el comportamiento correcto y siguieron pasando cuando el control sintético devolvió una identidad incorrecta de la misma forma. La aserción solo comprobaba la existencia del objeto. [Resultados ejecutados de la referencia débil](../evals/reportes/paso-6/hd-001-asserts-irrelevantes/resultado.md)
- **Decisión técnica.** Conservar la referencia débil como calibración y usar la referencia exacta para comprobar titular y motivo en duplicados, ámbito, conflicto en ambos órdenes e identificador vacío. [Referencia exacta](../evals/calibracion/hd-001-con-asserts.patch)
- **Verificación.** El piloto rechazó C01–C03 en la referencia débil con controles activados y cero fallos de aserción. La referencia exacta aprobó C01–C03 y detectó los resultados alternativos mediante fallos de aserción. [Resultado de la referencia exacta](../evals/reportes/paso-6/hd-001-con-asserts/resultado.md)
- **Revisión humana pendiente.** Integrante ___ · Fecha ___ · Decisión y fundamento ___ · Enlace a evidencia o acta ___

## M02 · Justificación de Gemini sobre casos borde

- **Origen conocido.** Respuesta real registrada de `gemini-3.5-flash-lite` para M02, rúbrica `1.0.0`. El criterio `BOR` recibió 1 y `ASE` recibió 0. [Respuesta real de M02](../evals/reportes/paso-7/real/m02.json) · [Rúbrica](../evals/rubrica_juez.v1.json)
- **Problema observado.** Gemini justificó `BOR` afirmando que faltaban casos que distinguieran duplicados de conflictos. M01 y M02 tienen las mismas entradas. Ambos preparan un duplicado con T1 y, en otro método, un conflicto con T1 y T2 en ambos órdenes. La diferencia está en las aserciones. [M01](../evals/calibracion_humana/m01.patch) · [M02](../evals/calibracion_humana/m02.patch)
- **Decisión técnica.** Conservar la salida original y registrar la objeción a la justificación de `BOR` para calibración. El rechazo por `ASE` coincide con el control determinista. El puntaje humano de `BOR` y su justificación quedan pendientes.
- **Verificación.** Se compararon los patches y los criterios del reporte real. La evidencia de `ASE` cita las tres aserciones débiles y el piloto comprobó que dejaban pasar salidas incorrectas. El reporte de acuerdo registra cero pares evaluables. [Resultados del Paso 7](../evals/reportes/paso-7/README.md) · [Acuerdo pendiente](../evals/reportes/paso-7/acuerdo.json)
- **Revisión humana pendiente.** Integrante ___ · Fecha ___ · Decisión y fundamento sobre `BOR` ___ · Enlace a hoja o consenso ___

## H-01 / SD-01 · Motivo de abstención de P3

- **Origen conocido.** Hallazgo identificado al revisar el código del prototipo. La evidencia anterior se fija en `bc71ea7bf86a9b5f7326b8412cd7ed5898e664d4`. La procedencia de las líneas originales no permite atribuir el defecto a IA. [Evidencia del antes](../docs/seguridad/modelo-amenazas.md#h-01--sd-01--seguimiento-de-la-corrección)
- **Problema observado.** En esa revisión, un motivo externo no catalogado podía llegar al historial y a `GENAI_RESULTADO`. La constatación anterior fue estática. [Contrato P3](../specs/001-prototipo-auditoria/contracts/api.md#L14)
- **Corrección.** El servicio valida los dos códigos de dominio y aplica `SOPORTE_INSUFICIENTE` como respaldo. Conserva la abstención con afirmaciones vacías y el `503` de los errores técnicos. [Validador corregido](../backend/src/hallazgos/recomendaciones.py#L62)
- **Verificación.** El Paso 9 ejecutó dos pruebas dirigidas. SD-01 comprobó cinco subcasos con doble local en el POST, historial, PostgreSQL y trazas. El otro caso comprobó el error técnico. Ambos aparecen aprobados en la salida del Paso 10. [Prueba SD-01](../backend/tests/test_componentes_p3.py#L143) · [Paso 9](bitacora-entregable-3.md#paso-9--corrección-defensiva-h-01--sd-01) · [Salida del Paso 10](../reports/seguridad/paso-10-ejecucion.txt)
- **Revisión humana pendiente.** Integrante ___ · Fecha ___ · Decisión y fundamento ___ · Enlace a evidencia o acta ___
