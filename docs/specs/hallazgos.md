# Hallazgos y lecciones aprendidas
| ID | Esperado | Observado en diseño | Corrección | Pendiente |
|---|---|---|---|---|
| F-01 | Probar uso efectivo | Registro CRM por sí solo no prueba publicidad | Evento fechado y evidenciado | Verificar datos de CRM real |
| F-02 | Hallazgo jurídicamente prudente | Ausencia de autorización puede obedecer a excepción o falta de fuente | Estados indeterminado y excepción verificada | Revisión jurídica |
| F-03 | Originalidad demostrada | OneTrust y Securiti tienen capacidades próximas | Acotar auditoría retrospectiva local | Comparación funcional profunda |
| F-04 | Proteger datos | El auditor podría replicar datos sensibles | Minimización, solo lectura, modelo local, pruebas de acceso | Implementación y pruebas |
| F-05 | Trazabilidad completa | Riesgo de requisitos huérfanos | Checker y pruebas de mutaciones | Validación semántica humana |

Lecciones: separar interpretación IA de evaluación determinista; no confundir objetivo NFR con medición; distinguir hipótesis de resultados y evidencias reales de ejemplos. No se ha validado producto ni originalidad definitiva.

## F-06 Conflicto entre políticas vigentes

- **Consulta pendiente con especialista.** ¿Qué criterio debe aplicarse cuando dos
  políticas vigentes y aplicables al mismo evento producen resultados incompatibles
  después de aplicar la precedencia publicada?
- **Trazabilidad.** RF-04, RF-05 y RF-07. RN-02, RN-04, RN-05 y RN-08.
  [Caso de aceptación](../../specs/001-prototipo-auditoria/spec.md#casos-candidatos-a-consulta-con-un-especialista).
- **Tratamiento provisional.** Registrar `INDETERMINADO` con las versiones de políticas
  y reglas, los resultados en conflicto y la evidencia. Remitir a revisión humana.
- **Registro de resolución.** Incorporar la fecha, la decisión del especialista, su
  justificación y las versiones afectadas cuando se resuelva la consulta.
