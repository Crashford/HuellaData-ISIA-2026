# Plan de implementación del prototipo de HuellaData

**Rama** `entregable-2` · **Fecha** 2026-12-04 · **Estado** Diseño aprobado para desglosar tareas
**Entrada** [Especificación actualizada](spec.md) · línea base aprobada `a4d2b81e52fe1c8fa29f275d30382b73bfa78a9f`

## Resumen

P1 ejecuta el agente del lado servidor y herramientas MCP, evalúa reglas por evento y prepara hallazgos para revisión humana. P2 reutiliza el snapshot de la misma auditoría y compara estados y referencias. P3 es obligatoria e integra RAG y GenAI sobre el hallazgo B. El orden de construcción se mantiene en P1, P2 y P3.

## Contexto técnico

- **Propuesta**. Monolito modular con Python 3.11+, FastAPI, React y PostgreSQL, ejecución local en contenedores conforme a la [arquitectura base](../../docs/specs/arquitectura.md). API y worker comparten código y base de datos. Cada módulo escribe sus propias tablas. Los orígenes CRM y documental, sus datos y las políticas del corpus son sintéticos. Se ejecutan el agente en el worker, el cliente y servidor MCP, la búsqueda de fragmentos en un índice versionado y la inferencia de un modelo generativo. Gemini es el proveedor elegido para P3 mediante un adaptador del servidor. El equipo debe identificar el proyecto y modelo de prueba. La verificación temprana confirma acceso y salida estructurada con datos sintéticos. Una respuesta preparada sirve como doble para pruebas aisladas y queda fuera de la aceptación de la demo.
- **Pruebas**. Contratos HTTP, reglas por casos Gherkin, aislamiento con dos organizaciones, reinicio del worker con base persistente y reproducción con un snapshot alterado. Usar el entorno de referencia de 4 vCPU, 8 GB y dos workers para mediciones posteriores de la línea base.
- **RNF**. RNF-01 a RNF-05 conservan sus metas originales como objetivos pendientes de medición operativa. RNF-06 se verifica mediante MCP contra fuentes sintéticas y controles de acceso y trazas. RNF-07 se verifica en recomendaciones para P3. La muestra completa de 30 casos con extracción queda pendiente. [Criterios y condiciones de medición](../../docs/specs/requisitos.md).
- **Límites**. P1 consulta las fuentes sintéticas exclusivamente mediante MCP de solo lectura. P2 ejecuta el motor desde el snapshot, sin volver a consultar MCP, RAG o GenAI. La extracción documental automática queda pendiente. La aplicación de políticas versionadas es obligatoria. La publicación de políticas y el flujo de aprobación interactivo quedan fuera del prototipo.

## Verificación constitucional

| Principio | Control del diseño y comprobación prevista |
| --- | --- |
| I · Trazabilidad | Los contratos y escenarios enlazan RF/RN y la RTM original. Validación estructural con el checker y validación semántica con la guía. |
| II · Evaluación determinista | BC-05 evalúa entradas selladas con versiones de BC-04. Comparación P2 y caso pendiente F-06. |
| III · Evidencia o abstención | P3 valida citas contra los fragmentos recuperados y registra abstención si el respaldo es insuficiente. P1/P2 mantienen independencia del modelo. |
| IV · Revisión humana | BC-06 exige evidencia y registro motivado. BC-04 consume solo aprobaciones de excepción registradas por el responsable. |
| V · Solo lectura | BC-03 ofrece operaciones documentadas y comprueba las denegaciones de escritura. |
| VI · Protección de datos | Datos sintéticos, autorización por organización y rol, referencias minimizadas y plazos configurables. |
| VII · Cambios generados con IA | Durante la implementación, revisión conjunta y en tiempo real. Registrar cambios, correcciones y comprobaciones en la bitácora existente. |

La revisión posterior al diseño identifica correspondencia con los siete principios. Los controles requieren ejecución posterior y los plazos propuestos siguen sujetos a aprobación.

## Estructura y responsabilidades

| Contexto | Módulo y propiedad | Comunicación |
| --- | --- | --- |
| BC-01 Identidad | `identidad` posee titulares y vínculos inequívocos. Un conflicto se devuelve sin fusión ni atribución. | Recibe eventos normalizados de BC-03 y devuelve resolución a BC-05. |
| BC-02 Autorizaciones | `autorizaciones` conserva historial de autorizaciones y revocaciones efectivas. | Recibe hechos documentales preparados por BC-03. Entrega historia y referencias para el instante evaluado a BC-05. |
| BC-03 Integraciones | `integraciones` posee catálogo, evidencia y cobertura por ámbito. Su servidor MCP expone solo lecturas paginadas de las fuentes sintéticas. | El cliente MCP del agente valida respuestas y BC-03 entrega DTO normalizados para BC-01/02/05. |
| BC-04 Cumplimiento | `cumplimiento` entrega versiones inmutables de políticas, reglas, precedencia y excepciones. | BC-05 fija la referencia al aceptar la solicitud. En P3 ejecuta recuperación RAG en un índice de fragmentos con ámbito por organización y versión del corpus. |
| BC-05 Auditoría | `auditoria` posee solicitudes, trabajos, snapshots, resultados y el motor de reglas puro. | El agente del lado servidor adquiere el trabajo, decide las lecturas permitidas según la etapa y la cobertura y coordina MCP, normalización, sellado, evaluación y publicación. Publica resultados finalizados por outbox a BC-06. Expone estado, exportación y reproducción. |
| BC-06 Hallazgos | `hallazgos` proyecta hallazgos preliminares y registra decisiones humanas. | Consume resultados finalizados de forma idempotente. En P3 solicita la recuperación a BC-04 y pasa los fragmentos a GenAI. Valida citas y guarda la recomendación o abstención en un registro separado de la evaluación y la revisión. |

Backend propuesto en `backend/src`, con módulos según la tabla y puntos de entrada API y worker. Interfaz de auditor en `frontend/src`. Pruebas de contrato e integración junto a las aplicaciones y escenarios de referencia en `docs/specs/features`.

La API autentica y autoriza por organización y rol. Los puertos internos reciben el ámbito de organización validado. Las consultas síncronas son lecturas entre módulos. Las publicaciones de fin de evaluación y revisión se registran en outbox junto a sus cambios. BC-06 consume la finalización con entrega al menos una vez y clave única de evaluación, sin modificar BC-05.

## Ejecución, cobertura y recuperación

1. **Aceptar.** validar intervalo, rol y selección de fuentes. Normalizar la petición y calcular su hash. Crear en una transacción la auditoría, su clave única por organización, el trabajo durable y las versiones de política y motor fijadas. Responder `202` tras confirmar. Repetición con mismo hash devuelve el mismo ID. Hash distinto con igual clave da `409`.
2. **Ejecutar.** El agente servidor reclama en el worker el trabajo con arrendamiento y generación, abre la sesión MCP y decide qué herramienta permitida invocar para el ámbito pendiente. Guarda intentos, cursores y páginas aceptadas. Si se pierde el arrendamiento, otro worker retoma desde el último punto confirmado. La generación impide escrituras de un proceso anterior. El fallo selectivo de documentos para C registra cobertura incompleta solo en ese ámbito.
3. **Sellar.** congelar una única representación canónica de las entradas, reglas, cobertura y evidencias, con digest almacenado por separado. Antes de sellar, una fuente requerida que sigue indisponible se registra como incompleta tras el presupuesto de intentos. Ausencia de autorización con cobertura completa produce un hallazgo preliminar cuando la regla lo determina. La falta de evidencia que impide decidir produce `INDETERMINADO`.
4. **Finalizar.** evaluar desde el snapshot y confirmar resultados, estado terminal y evento de salida en una transacción. Si el proceso cae tras el sellado, reusar el snapshot. Si cae después de finalizar, no volver a evaluar. Un fallo interno que agota el presupuesto deja la ejecución `FALLIDA` con diagnóstico sanitizado. Un fallo de fuente que permite evaluar eventos conocidos deja la ejecución `COMPLETADA_PARCIAL`. Una fuente operativa sin eventos observables queda explícita en cobertura y no origina eventos ficticios.
5. **Reproducir.** usar el snapshot retenido, comprobar digest y versiones, ejecutar el mismo motor y comparar los pares evento/regla, estados y referencias de evidencia. Aplicar la precedencia publicada. [F-06](../../docs/specs/hallazgos.md#f-06-conflicto-entre-políticas-vigentes) sigue pendiente y el conflicto sin precedencia produce `INDETERMINADO`.

## Recuperación, generación y trazas de la demo

B permanece abierto durante P2. Después de reproducir, el auditor solicita P3 mientras B está `PENDIENTE` o `EN_REVISION`. El cierre humano se registra al final de la demo integrada. BC-06 envía a BC-04 una consulta derivada de la regla, finalidad y motivo del hallazgo. BC-04 busca en el corpus versionado mediante un índice de texto de PostgreSQL propuesto para el prototipo. Devuelve los fragmentos ordenados con versión, localizador y texto minimizado. BC-06 entrega ese contexto al modelo generativo. La salida propone códigos del catálogo de acciones y citas. BC-06 coteja pertenencia y literalidad, comprueba si la clasificación versionada de la pauta permite esa acción para la regla y finalidad del hallazgo y publica solo el texto de catálogo respaldado. Un glosario que coincide por tema no aporta una pauta y produce `SOPORTE_INSUFICIENTE` aunque su extracto sea literal. El auditor verifica si la pauta realmente respalda la acción antes de cerrar B. Una indisponibilidad técnica produce un error de ejecución separado y requiere repetir la prueba.

La vista autorizada muestra el registro operativo en orden de secuencia. El backend registra inicio y fin de trabajo, resultado de llamadas MCP, sellado del snapshot, ejecución del motor y resultados de recuperación RAG e inferencia GenAI. El agente puede invocar `registrar_evento` para señalar cobertura parcial, reintentos agotados o una abstención validada. En C, la observación enlaza la cobertura documental del ámbito afectado y permite entender el `INDETERMINADO` producido por el motor.

El registro se guarda en el servidor en una tabla de solo adición y excluye claves, identificadores personales crudos, prompts completos y documentos completos. El historial de decisiones del auditor se guarda en BC-06. La herramienta de observación se limita al registro operativo. P3 usa permisos de lectura sobre la evaluación. F-06 conserva el tratamiento provisional determinado por reglas. [Contrato del registro](contracts/events.md#registro-operativo-de-la-auditoría).

## Artefactos y revisión

- [Decisiones de arquitectura y retención](research.md)
- [Modelo de datos y transiciones](data-model.md)
- [Contrato HTTP](contracts/api.md), [eventos y lecturas simuladas](contracts/events.md)
- [Cuatro diagramas de secuencia](sequences.md)
- [Guía de validación](quickstart.md)

El equipo aprobó el diseño y eligió Gemini para P3. Quedan por acordar los plazos de retención, el período de conservación del historial, la ventana de idempotencia y el alcance del ensayo de recuperación. El equipo también debe confirmar el proyecto y modelo concretos de Gemini y revisar las muestras del corpus sintético. La [prueba temprana](quickstart.md#prueba-temprana-de-inferencia-con-gemini) confirmará disponibilidad, salida estructurada y manejo de la clave exclusivamente en el servidor. F-06 requiere consulta con especialista. El diseño concluye antes de la generación de tareas.
