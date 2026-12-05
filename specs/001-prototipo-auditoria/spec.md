# Especificación funcional del prototipo de HuellaData

**Rama** `entregable-2` · **Fecha** 2026-12-04 · **Estado** Ajuste de alcance aprobado

El prototipo permite a un auditor examinar retrospectivamente el tratamiento de datos de una organización con fuentes sintéticas. Evalúa la finalidad y la autorización en el momento del evento, explica el resultado con evidencia y conserva la decisión humana sobre los hallazgos. La aceptación del prototipo exige ejecutar **Server-Side Agents, MCP, RAG y GenAI** en la misma demostración. El orden de construcción se mantiene en P1, P2 y P3.

## Escenarios de usuario y pruebas

### Historia 1. Solicitar una auditoría y revisar un hallazgo (P1)

Como auditor autorizado, quiero solicitar una auditoría para un intervalo, consultar sus resultados y cerrar un hallazgo sustentado, para que quede constancia de qué se observó y cómo lo valoré.

**Prioridad.** P1 es obligatoria y se construirá primero. Un agente que se ejecuta en el servidor coordina la lectura paginada mediante herramientas MCP de solo lectura, registra la cobertura y prepara las entradas para el motor determinista. El auditor puede comprobar las etapas coordinadas, las herramientas invocadas y sus resultados.

**Prueba independiente.** Con un auditor de prueba y fuentes sintéticas precargadas, solicitar una auditoría de un intervalo que incluya los tres casos siguientes. Verificar que la solicitud recibe una referencia y que el auditor puede consultar su estado y el resultado por evento y regla.

| Caso dado en el intervalo | Al consultar el resultado, el auditor verifica |
| --- | --- |
| Evento de facturación con identidad inequívoca, evidencia suficiente, cobertura completa y autorización de facturación vigente al ocurrir | `SIN_HALLAZGO` para la regla evaluada. Puede cotejar identidad seudonimizada, finalidad, instante del evento, vigencia y referencias del evento y de la autorización. |
| Envío publicitario demostrado, con cobertura completa, autorización exclusiva de facturación y sin excepción aplicable | `POSIBLE_INCONSISTENCIA` y un hallazgo preliminar. Puede cotejar el envío, la finalidad permitida, las referencias de ambas fuentes, el intervalo consultado y la regla que sustenta el resultado. |
| Evento conocido y fuente documental indisponible durante el intervalo pertinente | `INDETERMINADO`. Puede comprobar qué evidencia se obtuvo, qué fuente o intervalo quedó sin cobertura, el error registrado y el dato que impide decidir. El resultado queda disponible para revisión humana. |

Los tres casos corresponden al intervalo `[2026-11-01T00:00Z, 2026-11-02T00:00Z)`.
Las fuentes consultadas son un CRM y un repositorio documental simulados, con operaciones
documentadas de solo lectura expuestas por un servidor MCP. El agente debe intercambiar solicitudes y respuestas MCP durante la demo. La cobertura completa exige disponibilidad de todas las
fuentes requeridas para el caso durante el intervalo. Los contratos detallados quedan
para el diseño.

| Caso, titular e instante UTC | CRM simulado | Repositorio documental simulado | Cobertura y estado esperado |
| --- | --- | --- | --- |
| A · T-SIM-001 · 2026-11-01 09:00 | Facturación, evidencia `SIM-CRM-001` | `SIM-AUT-001`, facturación, vigente del 1 de octubre al 1 de diciembre de 2026 (UTC), sin revocación efectiva al evento | Ambas fuentes completas. `SIN_HALLAZGO` para la regla evaluada. |
| B · T-SIM-002 · 2026-11-01 10:00 | Envío publicitario, evidencia `SIM-CRM-002` | `SIM-AUT-002`, solo facturación, vigente del 1 de octubre al 1 de diciembre de 2026 (UTC), sin revocación efectiva al evento. No se registra excepción aplicable. | Ambas fuentes completas. `POSIBLE_INCONSISTENCIA` por ausencia de autorización aplicable a publicidad. |
| C · T-SIM-003 · 2026-11-01 11:00 | Envío publicitario, evidencia `SIM-CRM-003` | Fuente requerida indisponible. Vigencia y revocación desconocidas. El error queda registrado en `SIM-COB-003`. | CRM completo y cobertura documental incompleta. `INDETERMINADO`. |

Al cerrar el hallazgo del segundo caso, el auditor autorizado debe registrar la decisión, el motivo y la evidencia considerada. Al volver a consultarlo, ve esos datos, el actor, la fecha y el resultado original. Un intento de cierre sin registro completo se rechaza. La revisión queda en HuellaData y las fuentes conservan sus datos originales.

### Historia 2. Reproducir una evaluación (P2)

Como auditor autorizado, quiero obtener un paquete minimizado de una ejecución y comprobar su resultado con las entradas y reglas que se usaron.

**Prioridad.** P2 es obligatoria en la demostración. Se verifica después de P1 con la misma auditoría y permite comprobar el resultado aunque las fuentes hayan cambiado.

**Prueba independiente.** Para la demostración, reutilizar la auditoría finalizada de P1 y comparar los estados y las referencias de evidencia de los tres casos. Una auditoría sintética preparada con los mismos casos permite probar P2 de forma independiente. Con un paquete íntegro y la versión de reglas disponible, la repetición debe devolver los mismos estados y referencias de evidencia sin consultar las fuentes, invocar herramientas MCP, recuperar fragmentos RAG ni recurrir a GenAI. Si se altera el contenido del paquete o falta la versión de reglas, la reproducción debe informar el impedimento y quedar sin confirmación.

### Historia 3. Consultar recomendaciones con respaldo (P3)

Como auditor autorizado, quiero consultar una recomendación sobre un hallazgo, verificar su respaldo y saber cuándo la evidencia resulta insuficiente.

**Prioridad.** P3 y RF-08 son obligatorias. P3 se construye después de P1 y P2 y se demuestra con el hallazgo B de P1. En la prueba integrada, B permanece abierto mientras se ejecuta P2 y se consultan la recomendación y la abstención de P3. El auditor registra el cierre al final. La prueba aislada de P1 puede cerrar B como parte de su propio recorrido.

**Prueba independiente.** Usar un hallazgo sintético ya evaluado. En la demo integrada, usar B y dos versiones autorizadas del corpus sintético. RAG debe buscar fragmentos en tiempo de ejecución y pasar los resultados al modelo GenAI. La recomendación debe quedar visible para el auditor junto con los fragmentos recuperados.

1. **Con respaldo.** Si el corpus contiene una política versionada pertinente, GenAI propone una acción y la salida publicada cita un fragmento recuperado. El backend verifica el origen y la coincidencia literal del extracto. El auditor comprueba que el texto citado sustenta la acción en el contexto de B.
2. **Con evidencia insuficiente.** Si RAG solo recupera un glosario que menciona publicidad sin aportar una pauta aplicable, el sistema publica `ABSTENCION` con `SOPORTE_INSUFICIENTE`. La prueba también debe suministrar al backend una salida controlada del modelo que proponga una acción con una cita literal válida de ese glosario. El backend debe descartar la acción y publicar solamente la abstención.
3. **Revisión.** El auditor puede examinar ambas salidas, comprobar sus referencias y registrar su decisión. B conserva el estado `POSIBLE_INCONSISTENCIA` establecido por el motor.

### Casos límite

- Dos candidatos de identidad para un evento producen `INDETERMINADO` sin fusionarlos ni atribuirles el evento.
- Una autorización posterior al evento queda fuera de la evaluación de vigencia. Un envío en el instante de revocación efectiva queda fuera de la autorización revocada. Con cobertura completa y sin otra autorización ni excepción aplicable, el resultado es `POSIBLE_INCONSISTENCIA`.
- Una excepción pendiente produce `INDETERMINADO` cuando resulta pertinente para decidir. Una excepción aprobada produce `EXCEPCION_VERIFICADA` si resulta aplicable por alcance y vigencia, conforme a la precedencia vigente.
- Si las reglas aplicables entran en conflicto, se usa la precedencia publicada. Cuando falte, se registra `INDETERMINADO` con reglas y evidencia del conflicto y se remite el caso a revisión humana.
- El auditor de otra organización recibe una denegación que evita revelar la existencia del hallazgo. Un usuario sin rol autorizado tampoco puede solicitar auditorías, consultar el paquete ni cerrar hallazgos.

#### Casos candidatos a consulta con un especialista

| Caso | Regla y resultado esperado |
| --- | --- |
| Autorización revocada y excepción aprobada aparentemente aplicable | `RF-04`, `RF-06`, `RN-03` y `RN-05`. Según la precedencia de las [reglas vigentes](../../docs/specs/reglas.md), con identidad y cobertura suficientes una excepción verificada aplicable al instante del evento produce `EXCEPCION_VERIFICADA`. La revocación efectiva deja la autorización fuera de vigencia según RN-03. Si la evidencia no confirma el alcance o la vigencia de la excepción, RN-05 exige `INDETERMINADO` y revisión humana. En ese supuesto se abre o actualiza la consulta con la evidencia del caso. |
| Dos políticas vigentes y aplicables devuelven resultados distintos | `RF-04`, `RF-05`, `RF-07`, `RN-02`, `RN-04`, `RN-05` y `RN-08`. Las reglas vigentes ordenan estados según evidencia y excepciones, pero no fijan prioridad entre políticas aplicables. Si persiste el conflicto después de aplicar la precedencia publicada, el resultado en disputa queda `INDETERMINADO`. El auditor debe poder consultar las versiones, los resultados en conflicto y la evidencia remitida a revisión humana. Consulta pendiente [F-06](../../docs/specs/hallazgos.md#f-06-conflicto-entre-políticas-vigentes). |

El auditor puede solicitar P3 para hallazgos en `PENDIENTE` o `EN_REVISION`. Si el hallazgo está `CERRADO`, se rechaza la solicitud y el auditor todavía puede consultar las salidas anteriores.

## Requisitos

### Requisitos funcionales

Cada fila conserva los identificadores de la línea base. Las etiquetas de la RTM usan el mismo ID con prefijo `@`. **Parcial** indica que la fila especifica un comportamiento incluido y una parte aplazada.

| ID y reglas de la RTM | Cobertura propuesta y criterio verificable |
| --- | --- |
| RF-01 · RN-01, RN-09 | **Incluido, P1.** Correlacionar por identificador normalizado inequívoco dentro de la organización. Un conflicto queda sin atribución, según el caso de identidad ambigua. |
| RF-02 · RN-03, RN-06, RN-08 | **Parcial, P1.** Usar autorizaciones sintéticas preparadas con referencia documental, finalidad y versiones vigentes. Una fecha desconocida se conserva como tal. Pendientes la importación y extracción automatizadas de documentos para acotar la demostración a la evaluación. |
| RF-03 · RN-04, RN-09, RN-10 | **Incluido en el prototipo, P1.** Consultar fuentes sintéticas mediante herramientas MCP ejecutadas de solo lectura y campos necesarios. Mostrar las invocaciones, el intervalo, la cobertura y los errores. El fallo simulado de una fuente debe quedar registrado como cobertura incompleta. La integración con sistemas externos queda pendiente. |
| RF-04 · RN-05, RN-08 | **Parcial, P1.** Evaluar versiones inmutables de políticas y excepciones sintéticas precargadas. Solo aplicar excepciones con fundamento, evidencia, alcance, vigencia y aprobación registrada del responsable de políticas. Pendiente el flujo para publicar políticas y aprobar excepciones, pues la demostración parte de versiones ya preparadas. |
| RF-05 · RN-02, RN-04, RN-05 | **Incluido, P1.** Contrastar la finalidad evidenciada con la autorizada en el instante del evento y aplicar la precedencia vigente. Verificar con el envío publicitario del recorrido principal. |
| RF-06 · RN-03, RN-04, RN-05 | **Incluido, P1.** Evaluar autorizaciones y revocaciones efectivas con instantes UTC e intervalos que incluyen el inicio y excluyen el fin. Verificar con la autorización posterior y el límite de revocación. |
| RF-07 · RN-01, RN-04 | **Incluido, P1.** Distinguir cobertura insuficiente, falta de autorización aplicable con cobertura completa y operación autorizada. Mostrar evidencia, cobertura, regla y versión por resultado. Verificar con los tres casos principales. |
| RF-08 · RN-06, RN-09 | **Obligatorio, P3.** Recuperar fragmentos de políticas o documentos versionados con RAG y pasarlos a un modelo GenAI que produzca una recomendación con cita verificable o abstención. Los textos consultados se tratan como datos. La salida queda disponible para revisión humana y separada de la evaluación. Ampliar y validar el corpus para uso real queda pendiente. |
| RF-09 · RN-08, RN-10 | **Incluido en el prototipo, P1.** Un agente del lado servidor coordina la ejecución asíncrona desde el trabajo persistido, con avances, fallos e invocaciones MCP correlacionados. Repetir la misma clave y contenido devuelve la misma ejecución. Reutilizar la clave con contenido distinto se rechaza. La medición operativa de recuperación queda pendiente en RNF-05. |
| RF-10 · RN-07, RN-09 | **Incluido, P1.** Permitir revisión, propuesta de acción correctiva y cierre por auditor autorizado. Conservar decisión, motivo, actor, fecha y evidencia en un historial de solo adición. Verificar con el cierre y su consulta posterior. |
| RF-11 · RN-08, RN-09 | **Incluido, P2.** Exportar un paquete minimizado con entradas congeladas, cobertura, evidencia, hashes, versiones y salidas de extracción si se usaron. Verificar integridad y repetir la evaluación sin IA, según la historia 2. |
| RF-12 · RN-09 | **Incluido en el prototipo, P1.** Restringir acceso por rol y organización, ocultar datos crudos y comprobar que MCP solo exponga lecturas permitidas y rechace escrituras sobre las fuentes sintéticas. |

### Requisitos no funcionales y cobertura pendiente

| ID y reglas de la RTM | Cobertura propuesta o motivo del aplazamiento |
| --- | --- |
| RNF-01 · RN-10 | **Pendiente.** Los percentiles de latencia de lectura y encolado requieren una prueba de carga en el entorno de referencia. |
| RNF-02 · RN-10 | **Pendiente.** La latencia de auditoría con 100 eventos y hasta 20 documentos requiere el volumen de referencia y extracción documental. |
| RNF-03 · RN-10 | **Pendiente.** Los objetivos de capacidad y tasa de errores requieren una prueba de carga sostenida. |
| RNF-04 · RN-10 | **Pendiente.** La disponibilidad mensual requiere observación en funcionamiento. P1 sí exige que la solicitud y la consulta funcionen con recomendaciones deshabilitadas. |
| RNF-05 · RN-10 | **Pendiente.** Los límites de reintento, pérdida y recuperación requieren comprobar fallos y reinicios en un entorno operativo. P1 verifica el registro de cobertura incompleta cuando una fuente falla. |
| RNF-06 · RN-09 | **Parcial.** Comprobar en el prototipo 20 intentos cruzados y 10 intentos de escritura por MCP contra fuentes simuladas, con cero accesos o escrituras permitidos y cero identificadores crudos o secretos en las trazas y entradas de IA de prueba. La validación en sistemas externos queda pendiente. |
| RNF-07 · RN-06, RN-07 | **Parcial, P3 obligatoria.** Verificar cita o abstención para todas las afirmaciones críticas de la muestra de recomendaciones y cero decisiones jurídicas automáticas. Pendiente validar los 30 casos de extracción y recomendación de la línea base cuando ambas capacidades estén disponibles. |

### Entidades principales

- **Titular y evento de tratamiento.** Identidad seudonimizada, organización, operación, fuente, finalidad e instante.
- **Autorización y política.** Historial de finalidades y vigencias, revocaciones, reglas versionadas y excepciones aprobadas con alcance.
- **Fuente y evidencia.** Origen, intervalo consultado, cobertura, errores y referencias localizables de los datos usados.
- **Auditoría y snapshot.** Solicitud, estado, entradas congeladas, versiones y resultados por evento y regla.
- **Hallazgo, recomendación y revisión.** Señal preliminar, orientación con evidencia o abstención y decisión motivada del auditor.

## Criterios de éxito

### Resultados medibles

- **CE-01.** En una ejecución sintética, el auditor autorizado obtiene los tres estados esperados de P1, comprueba los datos y referencias de cada caso y puede volver a consultar el cierre con los cinco datos obligatorios. Repetir la misma solicitud devuelve la misma referencia.
- **CE-02.** La reproducción de la auditoría de P1 devuelve el 100 % de los estados y referencias de evidencia de sus tres casos con cero llamadas a fuentes, MCP, RAG o GenAI. Un paquete alterado queda sin confirmación.
- **CE-03.** RAG recupera fragmentos versionados para B. Para la política aplicable, el backend comprueba que todas las citas pertenezcan a la recuperación y coincidan literalmente, y el auditor comprueba que el texto sustente la acción. Para el glosario, una propuesta del modelo con extracto literal válido produce `ABSTENCION` con `SOPORTE_INSUFICIENTE` y sin acción publicada. La prueba observa también una inferencia real con cada corpus. Hay cero cambios de estado por IA y cero decisiones jurídicas automáticas.
- **CE-04.** Se deniegan los 20 intentos cruzados y los 10 intentos de escritura por MCP sobre fuentes sintéticas. La revisión de trazas y entradas de IA encuentra cero identificadores crudos o secretos.

- **CE-05.** Una prueba de extremo a extremo correlaciona por ID de auditoría los pasos del agente en el servidor, las herramientas MCP ejecutadas con su resultado, las versiones y localizadores de los fragmentos recuperados y la recomendación o abstención. Durante la reproducción P2 se observan cero llamadas MCP, RAG y GenAI. La prueba muestra los eventos ordenados de la auditoría y una observación del agente que enlaza la cobertura documental incompleta de C con el motivo de su estado `INDETERMINADO`. Se consulta la salida de P3 antes de registrar el cierre humano de B. Después del cierre se conserva el historial y se rechaza una solicitud de recomendación nueva. [Recorrido integrado](quickstart.md#prueba-de-extremo-a-extremo).

## Supuestos y decisiones del equipo

- La demostración usa solo datos sintéticos, roles de prueba, fuentes simuladas y versiones de política precargadas. Su alcance cubre auditoría retrospectiva y revisión humana. Una señal preliminar queda disponible para seguimiento humano. Las fuentes y el corpus son sintéticos. El agente servidor, el cliente y servidor MCP, la recuperación RAG y la inferencia GenAI deben ejecutarse y generar evidencia de la misma demo.
- La retención de evidencias, snapshots y logs debe poder configurarse. Los plazos se fijarán en el diseño detallado conforme a la constitución.

## Fuentes y trazabilidad

[Constitución ratificada](../../.specify/memory/constitution.md) ·
[Dominio](../../docs/specs/dominio.md) · [Reglas](../../docs/specs/reglas.md) ·
[Requisitos](../../docs/specs/requisitos.md) · [RTM](../../docs/specs/rtm.csv) ·
[Gherkin funcional](../../docs/specs/features/funcionales.feature) ·
[Gherkin no funcional](../../docs/specs/features/no-funcionales.feature).
