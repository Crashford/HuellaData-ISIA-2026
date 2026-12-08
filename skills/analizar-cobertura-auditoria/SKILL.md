---
name: analizar-cobertura-auditoria
description: Sigue las observaciones de cobertura del agente en la traza operativa de una auditoría hasta la cobertura incompleta y la evaluación resultante, sin exponer secretos ni datos crudos.
---

# Flujo de análisis de cobertura de auditoría

1. Recibir la traza sanitizada de una auditoría (`GET /auditorias/{id}/trazas`) junto con el resumen de auditoría (`GET /auditorias/{id}`).
2. Identificar las observaciones emitidas por el agente (`origen == "AGENTE"`) en la etapa `P1`, en particular `REINTENTOS_AGOTADOS` y `COBERTURA_PARCIAL`.
3. Extraer `referencia_interna` (`tipo == "COBERTURA"`, `id == <coberturaId>`) y `codigo_motivo` (ej. `FUENTE_NO_DISPONIBLE`).
4. Localizar el mismo `coberturaId` dentro de `auditoria.cobertura[]` y verificar:
   - `fuenteId` (ej. `documental`)
   - `ambito` (identificador ficticio del titular, ej. `T-SIM-003`)
   - `estado` (`NO_DISPONIBLE` o `PARCIAL`) y `errorCodigo`
5. Localizar en `auditoria.evaluaciones[]` las evaluaciones cuyo arreglo `coberturaIds` contenga ese mismo `coberturaId` y comprobar que el estado resultante sea `INDETERMINADO` (y no un falso conforme ni una falsa inconsistencia).
6. Confirmar que el resto de los casos con cobertura completa (A y B) no quedaron contaminados por el fallo selectivo y que no hay secretos, prompts ni identificadores crudos en la evidencia.
7. Guardar fecha, entrada sanitizada, resultado correlacionado y referencias en `skills/evidencia/analizar-cobertura-auditoria.md`.
