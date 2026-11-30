# DDD
| ID | Bounded Context | Responsabilidad | Agregado raíz |
|---|---|---|---|
| BC-01 | Identidad | Correlación exacta y resolución humana de conflictos | Titular |
| BC-02 | Autorizaciones | Historial de consentimientos y revocaciones por finalidad | Autorización |
| BC-03 | Integraciones | Registro de fuentes, eventos y cobertura | Fuente |
| BC-04 | Cumplimiento | Políticas y reglas publicadas, excepciones verificadas | Política |
| BC-05 | Auditoría | Ejecución, snapshot, evaluación y reproducción | Auditoría |
| BC-06 | Hallazgos | Revisión, recomendación y seguimiento | Hallazgo |

## Lenguaje ubicuo
Titular: persona a quien se refieren datos. Autorización: evidencia previa, expresa e informada cuando aplica. Finalidad: propósito identificado. Evento de tratamiento: operación fechada y evidenciada. Revocación efectiva: retiro aplicable a finalidad y momento, considerando restricciones legales. Excepción verificada: fundamento documentado aprobado por responsable. Cobertura: intervalo y fuentes consultadas, con errores explícitos. Hallazgo: señal preliminar, no infracción probada. Indeterminado: datos insuficientes o conflictivos. Snapshot: conjunto congelado de entradas y versiones.

## Agregados, entidades e invariantes
- Titular (raíz): VinculoOrigen (entidad); no fusionar coincidencias ambiguas, unicidad por organización, fuente e ID externo.
- Autorización (raíz): VersionAutorización y Revocación (entidades); historial inmutable, finalidades explícitas, intervalos [inicio, fin); no sobrescribir.
- Fuente (raíz): EventoTratamiento y Extracción (entidades); evento con ID de origen, instante UTC, finalidad y evidencia; registrar paginación y fallos.
- Política (raíz): Regla y Excepción (entidades); versión publicada inmutable, aprobación humana de excepciones con alcance temporal.
- Auditoría (raíz): Evaluación y Snapshot (entidades); un resultado por evento/regla/ejecución, idempotencia, reproducibilidad sin LLM con inputs congelados.
- Hallazgo (raíz): Evidencia y Revisión (entidades); no cerrar sin decisión humana y motivo, registro append-only de cambios.

## Value Objects
IdentificadorSeudónimo, FinalidadCódigo, InstanteUTC, IntervaloVigencia, ReferenciaEvidencia (fuente, ID, localizador, hash), NivelRiesgo, EstadoEvaluación (SIN_HALLAZGO, POSIBLE_INCONSISTENCIA, INDETERMINADO, EXCEPCION_VERIFICADA), CoberturaFuente (intervalo, estado y cursor), VersiónRegla. Inmutables, igualdad por valor.

## Context map
BC-03 provee DTO normalizados a BC-01/02/05 mediante capa anticorrupción. BC-01 publica vínculos confirmados; BC-02 publica historia; BC-04 provee política versionada; BC-05 consume estos contratos y publica hallazgos a BC-06. BC-06 no muta entradas históricas. Seguridad y aislamiento organizacional transversales. Consistencia transaccional dentro de cada agregado, eventual entre contextos mediante outbox.
