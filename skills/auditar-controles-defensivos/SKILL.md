---
name: auditar-controles-defensivos
description: Revisa controles defensivos en cambios propuestos por IA, desde la frontera de confianza y el contrato hasta la evidencia, la corrección y la regresión. Distingue revisión estática, ejecución y confirmación humana.
---

# Auditar controles defensivos

## Cuándo usarla e insumos

Úsala para revisar un cambio de seguridad propuesto por IA o verificar un control defensivo del prototipo. Reúne la revisión base y el diff, el modelo de amenazas y el ID del control, el contrato y las rutas de código, los resultados previos y el arnés disponible. Busca un artefacto o registro de generación si necesitas atribuir el cambio a IA. Si falta esa evidencia, registra la autoría como no demostrada.

## Pasos

1. Ubica el activo, la frontera de confianza, el actor o fuente y la operación autorizada. Traza qué dato cruza la frontera y dónde se valida, guarda o expone. Fija el resultado seguro con el contrato y conserva la revisión y rutas del estado anterior.
2. Clasifica lo encontrado por lectura como riesgo plausible o defecto confirmado estáticamente. Adjunta el tramo de código que sustenta la clasificación y su efecto previsto. Registra por separado cualquier ejecución previa comparable.
3. Si el alcance autoriza corregir, aplica el cambio en la frontera correspondiente y reutiliza el catálogo o regla vigente. Conserva el flujo válido y el contrato de errores. Diseña la regresión con datos sintéticos y dobles locales en las fronteras externas. Usa una prueba positiva del flujo autorizado y casos que comprueben el resultado seguro en cada salida afectada, como respuesta, almacenamiento o trazas.
4. Ejecuta las pruebas autorizadas en un entorno aislado. Registra revisión, comando, pruebas, resultado y omisiones. Cuenta por ID de control y anota los subcasos aparte. Conserva las etiquetas **revisión estática**, **comprobación ejecutada** y **confirmación humana**. Para la confirmación anota quién revisó, fecha, decisión y evidencia. Si aún falta, déjala pendiente.

## Ejemplo · H-01 / SD-01

En P3, la respuesta externa cruza la frontera del proveedor hacia el backend y puede acabar en el historial de recomendaciones y las trazas. La lectura de `bc71ea7` mostró que el motivo no vacío se publicaba tras quitar espacios. El backend corregido admite `SOPORTE_INSUFICIENTE` y `CITAS_INVALIDAS`, y usa el primero si falta el motivo, queda fuera del catálogo o tiene un tipo inesperado. Conserva `201 ABSTENCION` y afirmaciones vacías. Un fallo técnico sigue el contrato `503 GENERACION_NO_DISPONIBLE` sin publicar una recomendación. [Contrato P3](../../specs/001-prototipo-auditoria/contracts/api.md#L14) · [Antes y después de H-01](../../docs/seguridad/modelo-amenazas.md#h-01--sd-01--seguimiento-de-la-corrección) · [Validador](../../backend/src/hallazgos/recomendaciones.py#L62)

La regresión con doble local comprueba dos motivos válidos y tres entradas de respaldo en el POST, el historial, PostgreSQL y las trazas P3. El caso de error técnico verifica el `503` por separado. El Paso 9 ejecutó ambos casos dirigidos y el Paso 10 los volvió a ejecutar. La confirmación humana sigue pendiente y la procedencia de las líneas originales de H-01 no quedó documentada. [Regresión SD-01](../../backend/tests/test_componentes_p3.py#L143) · [Contrato de error técnico](../../backend/tests/contract/test_recomendaciones.py#L111) · [Salida del Paso 10](../../reports/seguridad/paso-10-ejecucion.txt) · [Registro humano](../revision-humana-entregable-3.md)
