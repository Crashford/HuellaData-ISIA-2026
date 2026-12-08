# Bitácora de decisiones y cambios de HuellaData

Registrar en esta bitácora cada decisión o cambio relevante de las siguientes etapas, con fecha, decisión o cambio, motivo, artefactos afectados, estado de revisión o verificación y hash del commit cuando esté disponible.

## 2026-12-04 · Cuatro componentes obligatorios en el prototipo

**Decisión del equipo.** Integrar y demostrar GenAI, Server-Side Agents, RAG y MCP en el prototipo. P3 y RF-08 pasan al alcance obligatorio. Se mantiene el orden de construcción P1, P2 y P3.

**Motivo.** P3 había quedado como ampliación. Se corrigió el alcance para que un recorrido demostrable incluya los cuatro componentes: el agente del lado servidor consulta las fuentes por MCP en P1, P2 reproduce desde entradas congeladas y P3 recupera fragmentos con RAG e invoca GenAI para recomendar o abstenerse en el hallazgo de P1.

**Requisitos y criterios afectados.** RF-03, RF-08, RF-09, RF-11, RF-12, RNF-05, RNF-06 y RNF-07. CE-02 comprueba la reproducción, CE-03 el respaldo o abstención, CE-04 los controles de acceso y escritura y CE-05 la evidencia correlacionada de los cuatro componentes. [Requisitos y criterios de aceptación](../../specs/001-prototipo-auditoria/spec.md).

**Artefactos afectados.** [Plan](../../specs/001-prototipo-auditoria/plan.md), [decisiones de arquitectura](../../specs/001-prototipo-auditoria/research.md), [modelo](../../specs/001-prototipo-auditoria/data-model.md), [API](../../specs/001-prototipo-auditoria/contracts/api.md), [eventos y MCP](../../specs/001-prototipo-auditoria/contracts/events.md), [secuencias](../../specs/001-prototipo-auditoria/sequences.md), [prueba integrada](../../specs/001-prototipo-auditoria/quickstart.md#prueba-de-extremo-a-extremo) y [checklist](../../specs/001-prototipo-auditoria/checklists/requirements.md).

**Estado.** Decisión de alcance confirmada por el equipo. Revisión del ajuste documental pendiente. La ejecución de la prueba de extremo a extremo queda para la implementación.

**Commit.** Pendiente de revisión del equipo.

## 2026-12-05 · Registro operativo y observaciones del agente

**Decisión de diseño.** Incorporar `registrar_evento` como herramienta interna del
agente servidor y guardar en el backend eventos estructurados por auditoría. El backend
registra los hitos automáticos. BC-06 conserva el historial de la revisión humana.

**Motivo.** La secuencia de eventos permite comprobar qué ocurrió en cada etapa.
En la demo, una observación enlaza el error documental de C con la cobertura que
explica su estado `INDETERMINADO`. El esquema acotado limita los datos guardados
y permite distinguir una abstención por evidencia insuficiente de un error técnico.

**Trazabilidad y artefactos.** RF-03, RF-08, RF-09, RF-10 y RF-11, RN-04, RN-06,
RN-07, RN-08, RN-09 y RN-10, y los controles de RNF-05, RNF-06 y RNF-07.
[CE-05 en la especificación](../../specs/001-prototipo-auditoria/spec.md#resultados-medibles),
[plan](../../specs/001-prototipo-auditoria/plan.md),
[decisión D-08](../../specs/001-prototipo-auditoria/research.md),
[modelo](../../specs/001-prototipo-auditoria/data-model.md),
[API](../../specs/001-prototipo-auditoria/contracts/api.md),
[contrato del registro](../../specs/001-prototipo-auditoria/contracts/events.md#registro-operativo-de-la-auditoría),
[secuencias](../../specs/001-prototipo-auditoria/sequences.md) y
[validación de la demo](../../specs/001-prototipo-auditoria/quickstart.md#demostración-del-registro-de-ejecución).

**Estado.** Diseño propuesto para revisión del equipo. La prueba integrada queda
pendiente de implementación.

**Commit.** Pendiente de revisión del equipo.

## 2026-12-05 · Orden de la demo, respaldo de citas y proveedor de P3

| Estado de revisión | Decisión o asunto | Justificación | Artefactos y comprobación prevista |
| --- | --- | --- | --- |
| Confirmado por el equipo | El hallazgo B queda abierto durante P2 y P3. El cierre humano se registra al final de la demo integrada. P1 aislada conserva su prueba de cierre. | Permite al auditor cotejar la reproducción y ambas salidas de P3 antes de decidir. | [Especificación](../../specs/001-prototipo-auditoria/spec.md), [guía](../../specs/001-prototipo-auditoria/quickstart.md#prueba-de-extremo-a-extremo) y [secuencias](../../specs/001-prototipo-auditoria/sequences.md). Observar B abierto durante ambos recorridos y registrar el cierre después de revisar las salidas. |
| Contrato propuesto para revisión | Admitir recomendaciones en `PENDIENTE` y `EN_REVISION`. Responder `409 HALLAZGO_CERRADO` si B está cerrado al solicitar o al publicar. | Hace explícito el ciclo de la revisión y evita guardar una recomendación nueva después de un cierre concurrente. | [Contrato HTTP](../../specs/001-prototipo-auditoria/contracts/api.md#publicación-y-cierre-en-p3). Probar los dos estados admitidos, el rechazo sin invocaciones tras el cierre y el cierre durante una generación. |
| Confirmado por el equipo | Una cita literal del glosario de publicidad sin pauta aplicable debe producir abstención. El auditor verifica el respaldo de la cita. | Un extracto puede ser auténtico y, aun así, carecer de una pauta para la acción. | [CE-03](../../specs/001-prototipo-auditoria/spec.md#resultados-medibles) y [prueba controlada](../../specs/001-prototipo-auditoria/quickstart.md#prueba-controlada-de-una-cita-literal-sin-respaldo). Forzar la propuesta con una cita literal y cotejar manualmente política y glosario. |
| Propuesta D-09 en revisión | Acotar acciones y clasificar la aplicabilidad con metadatos versionados del corpus sintético. | Permite rechazar la propuesta del glosario aun si pasa el cotejo literal. | [Modelo](../../specs/001-prototipo-auditoria/data-model.md), [decisión D-09](../../specs/001-prototipo-auditoria/research.md) y [API](../../specs/001-prototipo-auditoria/contracts/api.md). Revisar con el equipo el catálogo y las anotaciones. La prueba debe devolver `ABSTENCION`, `SOPORTE_INSUFICIENTE` y una lista de afirmaciones vacía. |
| Propuesta D-10 en revisión | Evaluar Gemini con datos sintéticos y clave solo en el servidor. Pendientes el proveedor definitivo, el modelo y el proyecto de prueba. | Se necesita comprobar una inferencia real y el manejo de la credencial antes de elegir el proveedor para la demo. | [Plan](../../specs/001-prototipo-auditoria/plan.md), [decisión D-10](../../specs/001-prototipo-auditoria/research.md) y [prueba temprana](../../specs/001-prototipo-auditoria/quickstart.md#prueba-temprana-de-inferencia-con-gemini). Ejecutar dos inferencias sintéticas, validar la salida y verificar ausencia de la clave en el navegador y logs. |

**Commit.** Pendiente de revisión del equipo.

## 2026-12-05 · Aprobación del diseño y elección de Gemini

**Confirmado por el equipo.** Se aprueba el diseño de P1, P2 y P3 y se elige Gemini como
proveedor de GenAI para P3. El orden de construcción sigue siendo P1 → P2 → P3. La
prueba de acceso a Gemini se programa al inicio con dos inferencias sintéticas, clave
solo en el servidor y sin adelantar la implementación de la historia.

**Justificación y verificación.** La prueba temprana permite descubrir problemas de
acceso y de salida estructurada antes de integrar P3. La demo integrada reutilizará la
misma auditoría y el auditor cerrará B después de observar la reproducción y las dos
salidas de P3. [Plan](../../specs/001-prototipo-auditoria/plan.md),
[decisión D-10](../../specs/001-prototipo-auditoria/research.md) y
[guía de validación](../../specs/001-prototipo-auditoria/quickstart.md).

**Pendientes.** Confirmar proyecto y modelo concretos para la verificación de Gemini,
revisar el catálogo y las muestras del corpus sintético y acordar retención, ventana de
idempotencia y alcance del ensayo de recuperación. F-06 sigue en consulta pendiente
con especialista y conserva el tratamiento provisional `INDETERMINADO`.

**Estado.** Diseño aprobado para generar tareas. La prueba de acceso y los recorridos
del prototipo aún deben ejecutarse.

**Commit.** Esta entrada se incorpora al commit local del diseño. El hash del commit
base se referencia en la lista de tareas que parte de él.

## 2026-12-05 · Reproducibilidad y dependencias de la lista de tareas

| Ajuste | Justificación y comprobación prevista |
| --- | --- |
| T031 y T032 programan `.env.example` y las instrucciones de instalación, arranque y pruebas en el README. T035 comprueba la revisión candidata desde un clon limpio y volúmenes nuevos. | La entrega debe poder reproducirse con la configuración de contenedores de T002 y con la clave de Gemini inyectada solo en el servidor. T035 también repite el recorrido integrado. |
| T033 y T034 programan dos skills propias bajo `skills/`, con evidencia de uso para trazabilidad y revisión de cobertura del caso C. | La evidencia fechada permitirá comprobar el uso de ambas skills sobre artefactos del prototipo. |
| T019 verifica el vencimiento al exportar y reproducir. T017 cubre ambos `410` con reloj controlado y archivos aún presentes. T027 conserva la limpieza física y la comprobación por categoría. | La verificación de P2 queda disponible antes de P3 y de la limpieza física. |
| T022 exige confirmar muestras, catálogo y criterios de aplicabilidad antes de cerrar los datos y resultados de prueba. T023 consume ese acuerdo. | La recuperación RAG y la prueba de abstención deben usar ejemplos y resultados aprobados por el equipo. |

**Artefactos.** [Lista de tareas](../../specs/001-prototipo-auditoria/tasks.md),
[especificación](../../specs/001-prototipo-auditoria/spec.md),
[plan](../../specs/001-prototipo-auditoria/plan.md) y
[contrato HTTP](../../specs/001-prototipo-auditoria/contracts/api.md).

**Pendientes.** Aprobar muestras, catálogo y aplicabilidad en T022. Confirmar acceso,
proyecto y modelo de Gemini en T001, ventana de idempotencia en T011, alcance del
ensayo operativo en T016 y plazos por categoría en T027. F-06 continúa en consulta
con el especialista. El análisis documental también identificó que T012 y T014
omiten citas explícitas a `Evaluación.riesgoPreliminar`, `Revisión.riesgoFinal`
y `Revisión.accionPropuesta` del modelo. El equipo puede revisar esa precisión
antes de aprobar la lista.

**Estado.** Ajustes listos para revisión documental. Se conserva P1 → P2 → P3; T001
puede ejecutarse temprano y T029/T035 mantienen una sola auditoría para agente,
MCP, RAG y Gemini. La comprobación desde un clon limpio corresponde a la
implementación futura.

**Commit.** Pendiente de revisión del equipo.

## 2026-12-07 · Campos de riesgo y acción en T012 y T014

**Ajuste.** T012 cita `Evaluación.riesgoPreliminar`. T014 cita
`Revisión.riesgoFinal` y `Revisión.accionPropuesta`. Los tres campos son opcionales
según el modelo y el contrato HTTP.

**Justificación y comprobación prevista.** La evaluación debe conservar el riesgo
preliminar cuando se haya producido, incluso después de una revisión humana. El
historial debe devolver el riesgo final y la acción propuesta en la revisión en
que el auditor los haya registrado. Las pruebas cubrirán también una evaluación
sin riesgo preliminar y una revisión válida que omita ambos campos. El ajuste
cierra la omisión de referencias detectada en el análisis de la lista anterior.

**Artefactos.** [Lista de tareas](../../specs/001-prototipo-auditoria/tasks.md),
[modelo](../../specs/001-prototipo-auditoria/data-model.md) y
[contrato HTTP](../../specs/001-prototipo-auditoria/contracts/api.md).

**Aprobación del equipo (2026-12-07).** El equipo aprobó el ajuste de T012 y T014
y autorizó el commit documental y la implementación de T001 y T002. La aprobación
mantiene la revisión del equipo antes de T003 y del primer commit de implementación.

## 2026-12-07 · Ejecución inicial de T001 y T002

**Base documental aprobada.** `f8e878d99e2fcccf6269d23b8b5640c4d4a0f665`.

**T001 abierta.** El sondeo detuvo la ejecución al detectar que faltaba
`GEMINI_API_KEY` en el servidor. El modelo tampoco está configurado. Se
comprobó el manejo de esa condición y la validación local de salidas sintéticas.
Quedan pendientes las dos inferencias y registrar el modelo efectivo.

**T002 verificada.** Se usó el proyecto aislado `huelladata-t002`, con API y
frontend publicados solo en el equipo local. Docker Compose inició los cuatro
servicios. El proxy y la API respondieron, el worker conectó a PostgreSQL y el
frontend compiló. Una fila sintética conservó su valor tras el reinicio de los
cuatro procesos. [Guía y evidencia](../../specs/001-prototipo-auditoria/quickstart.md).

**Estado de revisión.** Cambios de código y configuración asistidos por IA
presentados para revisión conjunta. Quedan para aprobación antes del primer
commit de implementación y de T003.

**Revisión previa al commit del entorno.** Se retiró el valor predeterminado de
la contraseña de PostgreSQL de `compose.yaml`. Compose requiere
`HUELLADATA_DB_PASSWORD` suministrada fuera de Git. El equipo aprobó registrar
el entorno y la evidencia de T002. T001 sigue abierta por falta de acceso a Gemini.

## 2026-12-07 · Fundamentos de sesión, transacciones y retención

**Base del entorno.** `29b23f893890cb941d06817a17559ca22d2bc2c3`.

| Decisión | Justificación y comprobación ejecutada |
| --- | --- |
| Contexto de sesión recuperado en el servidor a partir de un token Bearer opaco. PostgreSQL guarda el hash del token, su organización, su rol y su vencimiento. | El cliente no puede elegir su organización o rol por encabezado. Cuatro pruebas cubrieron contexto válido, `401` sin sesión válida, `403` por rol insuficiente y un `404` con el mismo código y mensaje para recurso ajeno o inexistente. El identificador de correlación se genera por respuesta. La prueba de recursos usó una ruta exclusiva de pruebas. |
| Migraciones SQL numeradas, con checksum y bloqueo transaccional al aplicarlas. Compose espera que finalicen antes de iniciar API y worker. | Aplicar dos veces la migración base conservó una sola versión. Contra PostgreSQL, una transacción fallida revirtió la escritura previa y una migración fallida revirtió el esquema que intentó crear. |
| Reloj UTC inyectable y plazos configurables de evidencias, snapshots, logs e historial. | Las pruebas usaron duraciones sintéticas por categoría y un reloj fijo para comprobar el límite de vencimiento. Cada categoría sin plazo configurado informa que sigue pendiente. Los valores de la demo se mantienen pendientes de aprobación en T027. |

**Verificación.** Nueve pruebas de T003/T004 aprobadas con PostgreSQL en el
proyecto aislado `huelladata-fundamentos`. La API y el proxy del frontend
respondieron tras el arranque y una nueva ejecución de la migración informó
«Esquema al día». T001 continúa abierta a la espera de las inferencias reales.

**Estado.** T003 y T004 verificadas. Cambios y pruebas preparados para revisión
conjunta del equipo antes del commit de implementación y de T005.

## 2026-12-07 · Contratos y datos sintéticos de P1

**Base de fundamentos.** `144d0c49a97aaad3a3681a7508935d1e991fe721`.

**Decisión de pruebas.** Los contratos HTTP usan la aplicación y sesiones de
prueba de PostgreSQL. El contrato MCP inicia el servidor por stdio y valida el
catálogo, la lectura paginada y el rechazo de una escritura. Para conectar esas
pruebas con la implementación de P1, la convención propuesta es cargar
`auditoria_abc.json` mediante `HUELLADATA_FUENTES_SINTETICAS` y fijar el contexto
del subproceso MCP con `HUELLADATA_MCP_ORG_ID`. Los estados esperados quedan en
las aserciones. El fixture contiene hechos de entrada, evidencias e
indisponibilidad documental limitada a C.

**Comprobación.** Se descubrieron 19 pruebas de backend con PostgreSQL aislado.
Pasaron las nueve de fundamentos y la validación del fixture. Los seis
escenarios HTTP llegaron a `POST /auditorias`, aún ausente, y los tres de MCP
identificaron que falta el servidor stdio de T008. No hubo errores de
descubrimiento. El recorrido exige que C quede `INDETERMINADO` y que la
observación del agente enlace el mismo ID de cobertura incompleta usado por
el motor. A y B deben conservar cobertura completa y sus estados respectivos.
El contrato de revisión exige motivo y evidencia para cerrar B.

**Estado.** T005 y T006 verificadas en la fase de preparación de pruebas.
Quedan pendientes la revisión del equipo, el commit del bloque y la
implementación de P1 desde T007. T001 sigue abierta.

**Artefactos.** [Tareas](../../specs/001-prototipo-auditoria/tasks.md),
[contrato HTTP](../../backend/tests/contract/test_auditoria_p1.py),
[contrato MCP](../../backend/tests/contract/test_mcp.py),
[fixture](../../backend/tests/fixtures/auditoria_abc.json) y
[recorrido](../../backend/tests/integration/test_recorrido_p1.py).

## 2026-12-07 · Identidad, MCP y motor determinista de P1

**Base de pruebas revisada.** `962209e3d20aef67af43b852b8ce94be89edaa38`.

| Decisión | Evidencia para revisión |
| --- | --- |
| La correlación busca un identificador normalizado exacto dentro de la organización y fuente. Las autorizaciones conservan vigencias inmutables en intervalos UTC con fin exclusivo. | La prueba deja sin atribución una identidad con dos candidatos, descarta una autorización posterior y comprueba la revocación antes y desde el instante efectivo. La fecha desconocida se conserva como tal. |
| Se usan dos herramientas MCP de solo lectura por stdio con el ámbito de organización fijado al iniciar el servidor. Se confirma página y cursor juntos en PostgreSQL. | Cliente y servidor negociaron MCP, listaron herramientas y ejecutaron llamadas paginadas. Se rechazó la escritura y la sesión no pudo registrar cobertura para otra organización. El repositorio documental falló solo en C. Un error posterior a una página dejó el cursor y los datos confirmados disponibles al reconectar. |
| El motor recibe las referencias de evidencia y cobertura y aplica la precedencia publicada a la evaluación RN-02. | A obtuvo `SIN_HALLAZGO`, B `POSIBLE_INCONSISTENCIA` y C `INDETERMINADO` con el ID de su cobertura documental incompleta. El conflicto F-06 devolvió `INDETERMINADO` con las versiones, estados candidatos y referencias. La consulta al especialista sigue pendiente. |

**Verificación.** Se descubrieron 28 pruebas de backend. Pasaron 22, incluidas
las nueve de fundamentos y los tres contratos MCP. Las otras seis devolvieron el
fallo esperado porque `POST /auditorias` aún no conecta la ejecución con el
agente. La observación del agente se comprobará en el recorrido integrado.
También pasaron el validador de especificaciones y sus seis pruebas documentales.

**Artefactos.** [Pruebas de componentes](../../backend/tests/test_componentes_p1.py),
[migración de cobertura](../../backend/migrations/002_integraciones.sql),
[tareas](../../specs/001-prototipo-auditoria/tasks.md) y
[reglas](reglas.md).

**Estado.** T007, T008 y T009 verificadas por componente. El bloque queda para
revisión conjunta antes de su commit y de T010. T001 sigue abierta.

**Revisión del equipo (2026-12-07).** Se aprobó explícitamente T007 y T009.
El equipo solicitó registrar el bloque T007–T009, con la evidencia de
verificación de MCP de T008, y continuar únicamente con T010–T013.

## 2026-12-07 · Registro, trabajo persistente, snapshot y agente

**Base revisada por el equipo.** `78f5a5a84c791806dbb451b076f73436488dfd5b`.

| Decisión | Comprobación ejecutada |
| --- | --- |
| Registrar observaciones y eventos automáticos con formato tipado y secuencia por auditoría. Las referencias se validan por organización y auditoría. | El reintento del mismo hecho devuelve el mismo acuse. Se rechazaron referencias de otra auditoría u organización y campos de clave, prompt, documento e identificador crudo. |
| Confirmar solicitud, trabajo y evento de outbox en una transacción. Reclamar trabajos con bloqueo de fila y comprobar la generación y el vencimiento antes de escribir. | Una operación fallida revirtió los tres registros. La misma clave y contenido devolvió el mismo ID y el contenido distinto dio conflicto. La ejecución reemplazada no pudo guardar cobertura, snapshot ni observaciones. La clave se conserva durante la vida de la auditoría hasta que el equipo defina la ventana pública. |
| Fijar las versiones al aceptar la solicitud y sellar su contenido canónico con SHA-256. Los resultados son únicos por auditoría, evento y regla. | Se rechazó el contenido alterado, se conservó el ID al repetir una evaluación y se verificaron una evaluación con riesgo preliminar y otra sin él. |
| El worker consulta las fuentes sintéticas mediante MCP por stdio y monta el fixture de Compose en solo lectura. Persiste el avance y reprograma los reintentos con un presupuesto por ámbito. | La prueba ejecutó el proceso del worker, confirmó tres fallos documentales solo en C y cotejó el mismo ID de cobertura incompleta en la observación del agente y el resultado `INDETERMINADO`. A quedó `SIN_HALLAZGO` y B `POSIBLE_INCONSISTENCIA`. Se verificaron el snapshot y los dos eventos de outbox. Las esperas se redujeron en la prueba. |

**Regresiones.** Se descubrieron 33 pruebas de backend. Pasaron 27. Las seis
restantes siguen en rojo porque falta `POST /auditorias`. La proyección y el
cierre humano de B esperan T014. La consulta HTTP de resultados, trazas y riesgo
preliminar espera T015. Los plazos de retención siguen pendientes de aprobación.

**Estado.** T010–T013 verificadas en sus límites. El bloque queda sin commit
para revisión del equipo antes de T014. T001 sigue abierta.

**Artefactos.** [Pruebas del worker y sus fundamentos](../../backend/tests/test_trabajos_p1.py),
[tareas](../../specs/001-prototipo-auditoria/tasks.md) y
[contrato de eventos](../../specs/001-prototipo-auditoria/contracts/events.md).

## 2026-12-07 · Pausa y publicación del avance de entrega 2

**Avance verificado.** T002–T010 y T013 conservaron su verificación. Se
descubrieron 33 pruebas de backend. Pasaron 27, incluida la ejecución directa
del worker que verificó A/B/C y la referencia de cobertura incompleta de C.

**Trabajo abierto.** T011 y T012 tienen verificación interna, pero permanecen
abiertas por los contratos HTTP de T015 y, para el riesgo preliminar de T012,
la comprobación posterior a la revisión humana de T014. T001 permanece abierta
porque no se ejecutaron las dos inferencias reales. T014 y las tareas siguientes
quedan pendientes. La ventana pública de idempotencia y los plazos de
retención siguen pendientes de decisión.

**Entrega.** Se detuvo la implementación y se solicitó guardar y publicar este
punto de control en `entregable-2`. [Estado de tareas](../../specs/001-prototipo-auditoria/tasks.md).

## 2026-12-08 · Revisión humana, recorrido HTTP y recuperación de P1

**Estado.** Verificación local realizada en `entregable-2`, a partir de
`4837b2b43cfcc437d9610c48569d04c6803ba4db`. Cambios asistidos con Codex, pendientes
de revisión conjunta del equipo y de commit. T001 permanece abierta mientras
falten las dos inferencias reales registradas.

| Decisión aplicada | Justificación y comprobación |
| --- | --- |
| BC-06 proyecta una posible inconsistencia por evaluación. Publica el acuse después de confirmar la proyección y el recibo del evento. C permanece visible como evaluación indeterminada con su cobertura. | El reenvío de la finalización tras interrumpir el worker antes del acuse conservó un solo hallazgo de B y el mismo ID. [Implementación de la revisión](../../backend/src/hallazgos/revision.py) · [Ensayo de recuperación](../../backend/tests/integration/test_recuperacion.py). |
| La revisión agrega un registro y actualiza la versión bajo bloqueo de fila. El servidor asigna actor e instante y exige referencias de evidencia de la evaluación. | Dos cierres simultáneos dieron `201` y `409`. El historial conservó una sola decisión de cierre con actor, fecha, motivo, evidencia y los campos opcionales entregados. Se registró el evento de la revisión en outbox. [Contratos P1](../../backend/tests/contract/test_auditoria_p1.py). |
| El catálogo sintético `POL-SIM-01@2` fija `MEDIO` como riesgo preliminar de RN-02 cuando hay posible inconsistencia. El valor sigue siendo opcional y la revisión conserva su propio riesgo. | Por HTTP, B conservó `MEDIO` antes y después del cierre con riesgo final `ALTO`. A y C omitieron el campo. La categoría se usa para verificar P1 con datos sintéticos. [Catálogo](../../backend/src/cumplimiento/politicas.py) · [Evidencia P1](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-p1--2026-12-08). |
| La aplicación enlaza la observación de C y su evaluación con el registro de cobertura por ID. | En Chrome se siguió el vínculo hasta `T-SIM-003` y se comprobó que la evaluación usaba la misma referencia. La traza mostró la lista y las llamadas de MCP. [Vista de auditoría](../../frontend/src/Auditoria.tsx). |
| T016 usa cortes controlados en cuatro puntos durables del proceso y simula el vencimiento del arrendamiento en la base aislada. | Se preservaron ID, página confirmada, sello y resultados según el punto de corte. En cada recorrido quedaron tres evaluaciones únicas y un hallazgo. El equipo aún debe acordar el entorno y alcance del ensayo operativo de RNF-05. [Comprobaciones del reinicio](../../specs/001-prototipo-auditoria/quickstart.md#ensayo-funcional-de-recuperación-t016). |

**Verificación.** 39 pruebas de backend aprobadas, incluidas las seis que
estaban pendientes de HTTP. Compilación Vite y recorrido desde Chrome
aprobados. Siguen pendientes la ventana pública de idempotencia, los plazos
de retención y la consulta F-06.

**Aprobación del equipo (2026-12-08).** Se aprueba P1, incluidas las
verificaciones de T011, T012 y T014–T016, y se autoriza su commit local.
La configuración del entorno se registra en un commit separado.

## 2026-12-08 · Configuración privada local con .env

**Decisión del equipo.** El archivo `.env` de la raíz es la fuente privada
para el desarrollo local. Centraliza las claves de API, tokens, usuarios,
contraseñas y URLs privadas de conexión. Una URL que incluye credenciales se
protege como un valor completo. Git ignora `.env` y `.env.example` registra
los nombres con valores privados vacíos.

**Justificación.** La misma configuración inicializa PostgreSQL y conecta la
API, el worker y las migraciones. Compose entrega a cada servicio únicamente
sus variables declaradas. La clave de Gemini llega a la API y el frontend
recibe el destino del proxy. Al agregar una variable, identificar su servicio
consumidor, documentar su nombre en la plantilla y dejar vacío su valor si
es privado. Los plazos aún sin consumidor se reservan en la plantilla.

**Verificación de T031.** En una copia temporal del árbol de trabajo, con un
`.env` creado a partir de la plantilla y valores ficticios, se verificó que
Git ignora `.env` y permite versionar la plantilla. Compose señaló cada una de
las tres variables obligatorias de la base cuando estaba ausente o vacía
sin imprimir los valores. El entorno arrancó con volumen nuevo y la API y
el worker se conectaron a la base configurada. El proxy del frontend respondió
y su proceso carecía de claves y variables de base de datos. El comando
documentado de Gemini informó la ausencia de clave. El caso separado de modelo
ausente identificó `GEMINI_MODEL`. Estas comprobaciones no hicieron inferencias.

**Estado.** T031 verificada y ajuste pendiente de revisión antes del commit.
T035 repetirá los controles para todas las variables vigentes desde el clon
limpio de la revisión candidata y ejecutará el recorrido integrado.

[Configuración de Compose](../../compose.yaml) · [Plantilla](../../.env.example) ·
[Arranque local](../../README.md#arranque-local-con-docker-compose) ·
[T031](../../specs/001-prototipo-auditoria/tasks.md#fase-1-preparación-y-acceso-temprano-a-gemini) ·
[T035](../../specs/001-prototipo-auditoria/tasks.md#fase-6-validación-integrada-y-revisión).

## 2026-12-08 · Exportación y reproducción de P2

**Base aprobada.** P1 quedó en `913878780119cabe28b9d43e35d0286be9d5a0e5`.
La configuración privada quedó separada en `d9a4640bd3114d980d90b60ab8bead7f5b7366c9`.

| Decisión | Justificación y comprobación |
| --- | --- |
| El agente P1 y la reproducción P2 comparten el evaluador determinista de entradas selladas. La API confirma las versiones retenidas y coteja el digest del paquete con el sello del servidor. | A/B/C conservaron estado y referencias. Un paquete con contenido alterado y digest recalculado por el cliente devolvió `422`. Una versión requerida indisponible devolvió `409`. [Contrato HTTP](../../specs/001-prototipo-auditoria/contracts/api.md) · [Pruebas HTTP](../../backend/tests/contract/test_reproduccion.py). |
| La ventana del paquete termina con el primer vencimiento aplicable del snapshot o de la evidencia requerida. La API consume los plazos configurados desde el entorno y conserva los plazos explícitos retenidos. | Con reloj controlado, exportar y reproducir devolvieron `410` al vencer aunque los datos seguían guardados. Los plazos definitivos y la limpieza física corresponden a T027. [Cálculo de vigencia](../../backend/src/auditoria/paquete.py) · [Configuración](../../compose.yaml). |
| La comparación se guarda con un evento operativo P2 propio. Las evaluaciones de P1 y las revisiones humanas se consultan sin modificarlas. | Los guardas de la prueba impidieron llamadas externas y el único evento P2 fue `MOTOR_EJECUTADO`. En Chrome, la descarga, las referencias A/B/C y el historial idéntico de B abierto se verificaron en una sola auditoría. [Prueba integrada P2](../../backend/tests/integration/test_reproduccion_p2.py) · [Evidencia](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-p2--2026-12-08). |

**Estado.** 45 pruebas de backend aprobadas, incluidas las 39 regresiones de
P1. La migración `007_reproducciones` ocupa el siguiente número disponible.
Se ajustaron en el plan de tareas los nombres previstos de las dos migraciones
posteriores. P2 queda pendiente de revisión del equipo y de commit. T001
sigue abierta y F-06 pendiente de consulta.

## 2026-12-08 · Sondeo de Gemini y preparación del contrato y corpus P3

**P2.** La bitácora sigue indicando revisión pendiente. La aprobación y el
commit del bloque quedan pendientes de confirmación del equipo.

| Asunto | Resultado y estado de revisión |
| --- | --- |
| T001 · Acceso real a Gemini | Se utilizó el comando de Compose con la configuración privada. El sondeo y el reintento devolvieron `HTTP 503` para política y glosario. No hubo modelo efectivo ni salidas válidas para verificar. T001 sigue abierta. [Evidencia](../../specs/001-prototipo-auditoria/quickstart.md#reintento-de-t001-por-compose--2026-12-08). |
| T021 · Contrato para revisión | Las seis pruebas de contrato quedaron en rojo por `404` de la ruta pendiente. Cubren apertura, cierre concurrente, consulta histórica y fallo técnico distinto de abstención. Los dobles se limitan a las fronteras propuestas de recuperación e inferencia. [Contrato de prueba](../../backend/tests/contract/test_recomendaciones.py). |
| T022 · Muestras, catálogo y aplicabilidad | El borrador propone un fragmento de política aplicable a la combinación `RN-02` + `PUBLICIDAD` + `VERIFICAR_AUTORIZACION_PUBLICIDAD`, y un glosario del mismo tema sin pautas ni acciones habilitadas. Se verificaron las huellas, el alcance de las etiquetas y la presencia del catálogo. El equipo aún debe confirmar los textos, el código y texto de la acción, y los criterios candidatos. Los ensayos de cita ajena o alterada y propuesta con cita literal del glosario quedan en rojo mientras falte P3. [Corpus preliminar](../../backend/tests/fixtures/corpus_p3.json) · [Pruebas de citas](../../backend/tests/integration/test_recomendacion_p3.py). |

**Estado.** Borrador y comprobaciones locales pendientes de revisión conjunta
y commit. T023 sigue pendiente.

## 2026-12-08 · Diagnóstico HTTP de T001

Se repitió el sondeo con `gemini-3.8-flash` y los mismos casos sintéticos.
Gemini devolvió `503 UNAVAILABLE` para la política y atribuyó el error a un
pico temporal de demanda del modelo. En el reintento, la política produjo una
recomendación con cita literal válida. El glosario quedó sin una respuesta
HTTP de error registrable y sin abstención válida. T001 sigue abierta.

El diagnóstico HTTP redactado se guardó en `gemini-t001.local.log`. Se
verificó su exclusión con `git check-ignore` y se comprobaron con datos
sintéticos la conservación de JSON, encabezados y HTML y el enmascarado de
secretos. [Comando de diagnóstico](../../specs/001-prototipo-auditoria/quickstart.md#prueba-temprana-de-inferencia-con-gemini).

## 2026-12-08 · Avance para continuar desde otro equipo

El equipo solicitó guardar y publicar el avance de `entregable-2`. El registro
incluye P2 verificada, las pruebas de contrato preparadas en T021, el borrador
de corpus de T022 y el diagnóstico sanitizado del sondeo. P2 y el borrador de
T022 conservan su revisión pendiente. T001 sigue abierta por la abstención
del glosario y T023 queda pendiente. El archivo privado de configuración y
el diagnóstico HTTP local están excluidos de Git.

[Estado de tareas](../../specs/001-prototipo-auditoria/tasks.md) ·
[Evidencia de P2](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-p2--2026-12-08).

## 2026-12-08 · Verificación de T001 con gemini-3.5-flash-lite

**Decisión.** Se probó `gemini-3.5-flash` (que devolvió `HTTP 503` en ambos casos) y se seleccionó `gemini-3.5-flash-lite` en `.env` local para completar el sondeo de acceso a Gemini.

**Comprobación ejecutada.** Desde `docker compose run --rm --no-deps api python scripts/verificar_gemini.py` con `GEMINI_API_KEY` entregada exclusivamente al contenedor `api`:
- `politica` (`POL-SIM-01`): `RECOMENDADA` con cita literal válida (`1245 ms`).
- `glosario` (`GLO-SIM-01`): `ABSTENCION` por respaldo insuficiente (`4640 ms`).

**Estado.** T001 queda verificada y habilita T024. Se mantiene `.env` ignorado por Git (`git check-ignore`). P2 y el borrador de corpus de T022 quedan listos para revisión y aprobación antes de implementar T023–T026.

[Evidencia de T001](../../specs/001-prototipo-auditoria/quickstart.md#verificación-de-t001-con-gemini-35-flash-lite--2026-12-08) ·
[Estado de tareas](../../specs/001-prototipo-auditoria/tasks.md).

## 2026-12-08 · Aprobación de P2 y del corpus P3 (T022)

**Aprobación del equipo.** Se aprueba **P2 · Exportación y reproducción** (T017–T020) y el corpus sintético de **T022** ([corpus_p3.json](../../backend/tests/fixtures/corpus_p3.json)) junto con el catálogo de acciones (`VERIFICAR_AUTORIZACION_PUBLICIDAD`), los criterios de aplicabilidad (`POL-SIM-01@1#publicidad` aplicable a `RN-02` + `PUBLICIDAD` + `VERIFICAR_AUTORIZACION_PUBLICIDAD`; `GLO-SIM-01@1#publicidad` sin pauta aplicable) y los resultados esperados en [test_recomendacion_p3.py](../../backend/tests/integration/test_recomendacion_p3.py). Se habilita el inicio de T023–T026.

## 2026-12-08 · Implementación y verificación de P3 (T023–T026)

| Decisión | Justificación y comprobación |
| --- | --- |
| Corpus versionado en PostgreSQL (`008_corpus.sql`) con verificación de huella SHA-256 y aislamiento por organización y versión (`CORPUS-SIM@1` y `CORPUS-SIM@2`). | `recuperar_fragmentos` devuelve `422 CORPUS_NO_DISPONIBLE` ante versiones inexistentes o de otra organización y emite `RAG_RESULTADO` sin textos completos. [corpus.py](../../backend/src/cumplimiento/corpus.py) · [recuperacion.py](../../backend/src/cumplimiento/recuperacion.py). |
| Adaptador servidor de Gemini con `urllib.request`, `responseSchema` y clave exclusiva en `GEMINI_API_KEY`. | Errores de configuración, HTTP, timeout o formato se clasifican en `ErrorGeneracion` y se devuelven como `503 GENERACION_NO_DISPONIBLE` sin publicar abstención ni exponer secretos. [gemini.py](../../backend/src/hallazgos/gemini.py). |
| Validación en dos fases (pertenencia/literalidad → `CITAS_INVALIDAS`; catálogo/aplicabilidad → `SOPORTE_INSUFICIENTE`) y revalidación transaccional `FOR UPDATE` del hallazgo antes de persistir (`009_recomendaciones.sql`). | Un cierre concurrente durante la inferencia devuelve `409 HALLAZGO_CERRADO` y descarta la salida. La abstención por soporte insuficiente registra `ABSTENCION_EVIDENCIA_INSUFICIENTE` del agente. [recomendaciones.py](../../backend/src/hallazgos/recomendaciones.py). |
| Endpoints `POST/GET /hallazgos/{id}/recomendaciones` y vista integrada en `Hallazgos.tsx`. | Permite solicitar recomendaciones para `CORPUS-SIM@1` y `CORPUS-SIM@2`, inspeccionar citas, abstención y errores técnicos, y consultar el historial paginado incluso tras el cierre. [rutas.py](../../backend/src/hallazgos/rutas.py) · [Hallazgos.tsx](../../frontend/src/Hallazgos.tsx). |

**Verificación.** 59/59 pruebas de backend aprobadas, compilación Vite exitosa y ensayo en vivo contra `gemini-3.5-flash-lite` con `RECOMENDADA` (`CORPUS-SIM@1`), `ABSTENCION` (`CORPUS-SIM@2`) y las cinco trazas P3 esperadas. [Evidencia de P3](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-p3--2026-12-08).

## 2026-12-08 · Retención física (T027) y pruebas de privacidad y aislamiento (T028)

**Plazos de retención aprobados.** `30` días para logs operativos, `90` días para evidencias, `90` días para snapshots y `365` días para el historial de decisiones humanas.

| Tarea | Comprobación ejecutada |
| --- | --- |
| T027 · Limpieza física por categoría | Migración `010_retencion.sql`, [retencion.py](../../backend/src/retencion.py) y [test_retencion.py](../../backend/tests/integration/test_retencion.py). Con reloj simulado: día 29 conserva todo; día 30 elimina físicamente logs; día 90 purga evidencias y elimina el snapshot conservando el historial con `evidenciasExpiradas: true`; día 365 elimina físicamente el historial. |
| T028 · Aislamiento, MCP y sanitización | [test_aislamiento_y_trazas.py](../../backend/tests/integration/test_aislamiento_y_trazas.py). Verificados 20 accesos cruzados entre organizaciones con `404` uniforme, 10 escrituras MCP denegadas (y `registrar_evento` ausente de `tools/list`), y cero secretos, prompts completos, documentos completos o datos crudos en trazas HTTP y base de datos. |

## 2026-12-08 · Prueba E2E integrada (T029)

**Verificación.** [test_demo_integrada.py](../../backend/tests/e2e/test_demo_integrada.py) aprobó en `21.366s` siguiendo un único ID de auditoría desde P1 (agente + MCP real), apertura de B (`EN_REVISION`), P2 (reproducción con cero llamadas externas), P3 (RAG real + dos inferencias reales con `gemini-3.5-flash-lite`), cierre humano final y `409 HALLAZGO_CERRADO` posterior conservando las salidas previas. [Evidencia T029](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-la-prueba-e2e-integrada-t029--2026-12-08).

## 2026-12-08 · Documentación final (T032), skills propias (T033–T034) y cierre documental (T030)

- **T032**: [README.md](../../README.md) actualizado con el estado completo de P1/P2/P3/Fase 6 y comandos separados para validación documental, pruebas sin proveedor externo y pruebas con Gemini en servidor.
- **T033**: Creada [skills/verificar-trazabilidad/SKILL.md](../../skills/verificar-trazabilidad/SKILL.md) y ejecutada sobre `RF-08` con evidencia en [skills/evidencia/verificar-trazabilidad.md](../../skills/evidencia/verificar-trazabilidad.md).
- **T034**: Creada [skills/analizar-cobertura-auditoria/SKILL.md](../../skills/analizar-cobertura-auditoria/SKILL.md) y ejecutada sobre el caso C (`EV-SIM-003` / `T-SIM-003`) con evidencia en [skills/evidencia/analizar-cobertura-auditoria.md](../../skills/evidencia/analizar-cobertura-auditoria.md).
- **T030**: Verificada la bitácora completa y ejecutados `python tools/check_specs.py` y `python -m unittest discover -s tests -v` (`6/6 OK`).

## 2026-12-08 · Reproducibilidad desde clon limpio (T035)

**Verificación.** Clon limpio de la revisión candidata `7c825f09aad23dd2251c20c5b43089256cf18de4` levantado con volumen nuevo siguiendo únicamente `README.md`, `.env.example` y `compose.yaml`. Aprobaron el control de `.env` ignorado, el aislamiento de secretos en `frontend`, `/health`, `check_specs.py`, `tests/` (`6/6`), `vite build` y la prueba E2E **T029** (`8.349s`) con `gemini-3.5-flash-lite`. [Evidencia T035](../../specs/001-prototipo-auditoria/quickstart.md#evidencia-de-reproducibilidad-desde-clon-limpio-t035--2026-12-08).
