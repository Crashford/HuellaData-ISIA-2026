# Evidencia de uso · `analizar-cobertura-auditoria`

- **Fecha**: `2026-12-08`
- **Skill ejecutada**: [`skills/analizar-cobertura-auditoria/SKILL.md`](../analizar-cobertura-auditoria/SKILL.md)
- **Entrada sanitizada**: Traza operativa y detalle de auditoría sintética A/B/C (`auditoriaId: 473d433b12a8437ca5a4fd3fa3b770c7`, organización `ORG-SIM`, intervalo `2026-11-01T00:00:00Z`–`2026-11-02T00:00:00Z`, caso C: `EV-SIM-003` / `T-SIM-003`).

## Recorrido de correlación ejecutado

1. **Observaciones del agente en `GET /auditorias/{id}/trazas?etapa=P1&origen=AGENTE`**:
   - `REINTENTOS_AGOTADOS` (`estado: AGOTADO`, `codigo_motivo: LIMITE_REINTENTOS`, `referencia_interna.tipo: COBERTURA`).
   - `COBERTURA_PARCIAL` (`estado: PARCIAL`, `codigo_motivo: FUENTE_NO_DISPONIBLE`, `referencia_interna: {tipo: "COBERTURA", id: <coberturaId_C>}`).
2. **Registro en `auditoria.cobertura[]`**:
   - El identificador `<coberturaId_C>` corresponde a `fuenteId: "documental"`, `ambito: "T-SIM-003"`, `estado: "NO_DISPONIBLE"`, `errorCodigo: "FUENTE_NO_DISPONIBLE"`.
   - El cursor interno de la fuente permanece oculto y el ámbito usa únicamente el identificador ficticio `T-SIM-003`.
3. **Evaluación en `auditoria.evaluaciones[]`**:
   - `eventoId: "EV-SIM-003"`, `idRN: "RN-02"` incluye exactamente `<coberturaId_C>` en `coberturaIds[]` y produce `estado: "INDETERMINADO"`.
4. **Aislamiento del fallo selectivo**:
   - Caso A (`EV-SIM-001` / `T-SIM-001`) mantuvo cobertura completa y `SIN_HALLAZGO`.
   - Caso B (`EV-SIM-002` / `T-SIM-002`) mantuvo cobertura completa y `POSIBLE_INCONSISTENCIA` (`riesgoPreliminar: MEDIO`).
   - Auditoría finalizó en estado `COMPLETADA_PARCIAL`.

## Referencias verificadas

- Implementación del agente y registro: `backend/src/auditoria/agente.py`, `backend/src/auditoria/registro.py`.
- Pruebas automatizadas que confirman esta correlación:
  - `backend/tests/integration/test_recorrido_p1.py`
  - `backend/tests/integration/test_aislamiento_y_trazas.py`
  - `backend/tests/e2e/test_demo_integrada.py`
