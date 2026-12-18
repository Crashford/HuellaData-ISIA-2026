# Contratos de eventos y lecturas de fuentes

## Eventos de dominio

Cada evento persistido tiene `{eventoId, tipo, esquemaVersion:1, orgId, agregadoId, versionAgregado, ocurridoEn, correlacionId, payload}`. Las referencias se resuelven dentro de la organización. La entrega es al menos una vez. Cada consumidor controla duplicados por `eventoId` y por identidad de negocio. Los eventos transportan referencias, códigos y estados. La evidencia documental se consulta mediante puertos con autorización.

| Tipo | Emisor y punto de persistencia | Payload de versión 1 y consumidor |
| --- | --- | --- |
| `AuditoriaSolicitada` | BC-05, al confirmar petición y trabajo en la misma transacción. | `{auditoriaId, desde, hasta, fuentes[], politicaRefs[], motorVersion}`. Señal de trazabilidad. El worker reclama el trabajo directamente de la tabla durable. |
| `AuditoriaFinalizada` | BC-05, al confirmar estado terminal y resultados. | `{auditoriaId, estado, snapshotId?, totalEvaluaciones, coberturaIncompleta}`. BC-06 consulta por un puerto interno los resultados elegibles y materializa un hallazgo por evaluación. El seguimiento usa `auditoriaId` como correlación. Un estado fallido sin resultados no crea hallazgos. |
| `HallazgoRevisado` | BC-06, al agregar revisión y cambiar la versión del hallazgo. | `{hallazgoId, evaluacionId, revisionId, decision, estado}`. Queda disponible para trazabilidad interna. El auditor puede solicitar una recomendación de P3 desde la vista del hallazgo. |

El publicador reclama filas de outbox y confirma la entrega solo después de que el consumidor confirma su transacción. Si se reinicia antes del acuse, entrega de nuevo. BC-06 registra el evento procesado junto con la proyección. Los registros deduplicados se conservan mientras todavía pueda repetirse la entrega.

## Registro operativo de la auditoría

El backend guarda eventos estructurados en una tabla de solo adición en el servidor. Este registro se consulta por auditoría y tiene su propio plazo de retención. El historial de revisión humana pertenece a BC-06 y los eventos de dominio siguen su contrato de outbox.

**Formato v1.** `{evento_id, auditoria_id, fecha_hora, etapa, tipo_evento, estado, origen, ejecucion_id, secuencia, codigo_motivo?, referencia_interna?, detalles?}`. El servidor asigna la fecha y hora UTC, el identificador y una secuencia creciente por auditoría. `etapa` admite `P1`, `P2` y `P3`. `origen` distingue `BACKEND` de `AGENTE`. La marca temporal describe el registro. La secuencia establece el orden de lectura, incluso si dos eventos tienen la misma marca temporal. `referencia_interna` tiene tipo e ID opaco y se resuelve dentro de la organización y auditoría autorizadas. `detalles` admite únicamente los campos definidos para el tipo correspondiente.

| Tipo automático | Momento y datos permitidos |
| --- | --- |
| `TRABAJO_INICIADO`, `TRABAJO_FINALIZADO` | BC-05 registra el inicio y el desenlace de cada intento del worker. Incluye intento, generación y estado del trabajo. Si el worker cae, la recuperación registra el fin del intento interrumpido al detectar el arrendamiento vencido. |
| `MCP_RESULTADO` | El cliente registra método, sesión, solicitud, herramienta cuando aplique, versión negociada y estado después de la respuesta, denegación o timeout. Los detalles omiten argumentos y respuestas sin filtrar. |
| `SNAPSHOT_SELLADO` | BC-05 registra la referencia del snapshot al confirmar el sellado. |
| `MOTOR_EJECUTADO` | BC-05 registra éxito o error en P1 y P2. En éxito referencia la evaluación o la comparación y la versión del motor aplicada. |
| `RAG_RESULTADO` | BC-04 registra el resultado de la búsqueda en P3, con versión de corpus y referencias a los fragmentos recuperados. |
| `GENAI_RESULTADO` | BC-06 registra identificador de invocación, versión de modelo, estado y referencia a la salida validada o código de error en P3. Distingue `ABSTENCION` de `ERROR`. |

### Herramienta interna `registrar_evento`

Firma propuesta: `registrar_evento({auditoria_id, etapa, tipo_evento, estado, codigo_motivo?, referencia_interna?}) → {evento_id, fecha_hora, secuencia}`. El agente del servidor la invoca con el contexto autenticado del trabajo o ejecución P3. El backend valida la relación entre auditoría, ejecución y referencia interna, y completa los demás campos. Acepta estas observaciones sobre resultados ya registrados:

| Tipo del agente | Estado | Código de motivo y referencia |
| --- | --- | --- |
| `COBERTURA_PARCIAL` | `PARCIAL` | `FUENTE_NO_DISPONIBLE` y referencia a la cobertura del ámbito afectado. |
| `REINTENTOS_AGOTADOS` | `AGOTADO` | `LIMITE_REINTENTOS` y referencia a la extracción o trabajo. |
| `ABSTENCION_EVIDENCIA_INSUFICIENTE` | `ABSTENCION` | `SOPORTE_INSUFICIENTE` y referencia a la salida validada de P3. |

La herramienta se ejecuta como un puerto interno del backend y queda fuera de la API pública, del catálogo MCP y de las herramientas disponibles para el modelo. Un agente puede observar la salida validada de P3 mediante una referencia de solo lectura. Solo el backend produce los tipos automáticos. Las observaciones aportan contexto a la traza. La cobertura, el estado del motor y las decisiones del auditor se escriben en sus respectivos módulos.

Persistir los hitos de trabajo y sellado junto al estado que los origina cuando comparten transacción. Aplicar una clave de deduplicación por ejecución, tipo, origen y hecho registrado, usando el ID de llamada para MCP y la referencia de dominio para una observación. Un reintento devuelve el mismo acuse para la misma observación. Antes de aceptar un evento, validar tipos, estados, códigos y referencias contra listas permitidas. El registro excluye claves y credenciales, identificadores personales crudos, prompts completos y documentos completos. La vista muestra descripciones derivadas del código y referencias autorizadas.

## Intercambio MCP de solo lectura

El agente en el worker usa un cliente MCP y un servidor BC-03 en un proceso separado con transporte stdio. Propuesta de revisión de protocolo para fijar en cliente y servidor: `2025-11-25`. El cliente negocia la sesión con `initialize` y `notifications/initialized`, descubre las herramientas con `tools/list` y consulta con `tools/call`. El servidor declara la capacidad de herramientas y publica esquemas de entrada y salida. La vista de demostración usa registros sanitizados emitidos por el transporte real, con versión negociada, ID de sesión, ID de solicitud, método, herramienta y resultado. [Ciclo de vida de MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) · [Contrato de herramientas MCP](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).

| Operación permitida | Entrada y salida |
| --- | --- |
| `listar_eventos(desde, hasta, cursor?, limite)` | CRM simulado. Devuelve `{items:[{eventoId, identificadorFicticio, instante, finalidad, evidencia}], siguienteCursor?}`. |
| `consultar_historial(identificadorFicticio, hasta, cursor?, limite)` | Repositorio documental simulado. Lee el historial necesario para decidir la vigencia hasta el instante del evento, incluidas versiones previas al intervalo de auditoría. Devuelve `{items:[{id, tipo, finalidades, desde, hasta?, efectivaDesde?, evidencia} \| {id, tipo:"DOCUMENTO", paginas, evidencia}], siguienteCursor?}`. Un ítem `DOCUMENTO` es solo una referencia: no trae texto. |
| `leer_documento(documentoId)` | Repositorio documental simulado (RF-02). Devuelve `{documentoId, paginas:[texto], evidencia}` para un documento referenciado en el historial, con hasta 10 páginas de 20 000 caracteres. |

**Extracción documental (RF-02).** Tras capturar el historial, el worker lee cada `DOCUMENTO` con `leer_documento` y lo envía a Gemini con su credencial propia (`GEMINI_EXTRACCION_API_KEY`, distinta de la clave de P3 que solo tiene la API). Al proveedor llegan únicamente el texto de las páginas y el catálogo de finalidades. `autorizaciones/extraccion.py` conserva un campo solo si una cita literal de la página lo respalda, y una fecha solo si esa cita la contiene escrita. Si no, la fecha queda desconocida y no se inventa. El texto se descarta. El snapshot sella por documento `{documentoId, estado: EXTRAIDA | ABSTENCION | ERROR, registro, citas, modelo, paginas}`, y P2 reevalúa esas extracciones selladas sin volver a llamar al proveedor. Un documento sin extracción utilizable deja INDETERMINADO al evento del titular, con la referencia del documento como evidencia. Un `ERROR` técnico además deja la auditoría en `COMPLETADA_PARCIAL`.

El servidor obtiene el contexto de organización de un ámbito fijado por el worker al abrir el proceso, y valida la fuente, el cursor y los argumentos según sus esquemas. El cliente valida el resultado estructurado antes de normalizarlo. Una llamada a una herramienta de escritura se rechaza y queda visible en la traza. Evidencia devuelve `{fuenteId, idOrigenFicticio, localizador, hash}`. Cada página exitosa se guarda junto con el cursor siguiente en una transacción. Agotar las páginas requeridas certifica cobertura del ámbito. `FUENTE_NO_DISPONIBLE` y `TIMEOUT` quedan registrados con alcance del fallo. `OPERACION_DENEGADA` identifica una operación ajena a la lista permitida. Un reinicio retoma la paginación desde el cursor confirmado. Si el cursor ya no permite continuar de forma consistente, se registra el ámbito como incompleto y se preserva la evidencia válida disponible.

Para la demostración, el repositorio documental simula indisponibilidad únicamente en la consulta de `T-SIM-003`. La política propuesta de reintentos simulados usa el objetivo de RNF-05 como referencia, con hasta tres intentos por consulta durante 300 s, timeout de 30 s y esperas de 15 y 30 s. Las pausas se guardan en el trabajo. Se reinicia el worker sin reiniciar el presupuesto. La indisponibilidad persistente produce cobertura incompleta y permite completar parcialmente la auditoría. Cifras y recuperación operativa quedan pendientes de medición.

## Intercambio interno de P3

BC-06 llama a BC-04 con `{orgId, corpusVersion, idRN, finalidad, motivoCodigo}`. BC-04 ejecuta la búsqueda y devuelve los fragmentos versionados. BC-06 invoca GenAI con la vista minimizada del hallazgo y esos fragmentos. Registra junto a su resultado el identificador de inferencia y el modelo. Son intercambios correlacionados por auditoría y ejecución P3 en la vista de trazas. La creación de una recomendación no publica un nuevo resultado de auditoría.

**Trazabilidad**. RF-03/08/09/10/11/12 y RN-04/06/07/08/09/10.
