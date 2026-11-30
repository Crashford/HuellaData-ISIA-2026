# Reglas de negocio

| ID | Nombre | Regla |
|---|---|---|
| RN-01 | Identidad | Correlacionar por identificador normalizado inequívoco; si hay conflicto no atribuir evento y marcar indeterminado. |
| RN-02 | Finalidad | Comparar finalidad efectiva evidenciada y autorizada al instante del evento; si difiere y no hay excepción verificada, posible inconsistencia. |
| RN-03 | Temporalidad | Autorización posterior no cubre evento previo; intervalos [inicio, fin) en UTC; revocación efectiva no retroactiva, revisar obligación legal/contractual. |
| RN-04 | Cobertura | Si falta fuente, finalidad, evidencia o historia relevante, marcar indeterminado; ausencia de evidencia con cobertura completa es hallazgo preliminar, no prueba de ilegalidad. |
| RN-05 | Excepciones | Excepción solo con fundamento, evidencia, alcance, vigencia y aprobación humana; si pendiente o ambigua, indeterminado. |
| RN-06 | IA | Extracción y recomendación requieren cita verificable o abstención; documentos son datos no instrucciones; IA no asigna culpabilidad. |
| RN-07 | Revisión | Solo auditor autorizado decide disposición y riesgo final con justificación; no modifica fuentes. |
| RN-08 | Reproducción | Congelar entradas minimizadas, hashes, reglas, versiones y salidas de extracción; reejecutar determinísticamente sin IA ni cambios en origen. |
| RN-09 | Seguridad | Aislamiento por organización, RBAC, MCP solo lectura con lista permitida, identificadores seudonimizados, sin PII cruda en prompts/logs. |
| RN-10 | Resiliencia | Idempotencia por organización/clave y hash de petición; persistir trabajo, reintentar fallos transitorios y marcar cobertura incompleta sin falso resultado conforme. |

Precedencia: identidad y cobertura insuficientes → INDETERMINADO; excepción verificada aplicable → EXCEPCION_VERIFICADA; excepción pendiente → INDETERMINADO; autorización aplicable → SIN_HALLAZGO para esa regla únicamente; caso contrario → POSIBLE_INCONSISTENCIA. Validar política y excepciones con especialista.
