# Constitución de HuellaData

## Principios fundamentales

### I. Trazabilidad entre requisitos, reglas y pruebas

Cada requisito funcional o no funcional debe tener un identificador estable y una fila en
la matriz de trazabilidad (RTM) que identifique sus contextos de dominio, reglas y escenarios
Gherkin por archivo y etiqueta. Todo cambio debe identificar el impacto en esos vínculos.
Cuando exista una prueba ejecutable, la revisión debe enlazarla con el escenario y registrar
el resultado y la versión probada. Un escenario escrito acredita especificación. La
validación del comportamiento requiere evidencia de ejecución.

**Comprobación.** Ejecutar `python tools/check_specs.py` y, por cada regla afectada,
`python tools/check_specs.py --impacto <ID-RN>`. Revisar que los escenarios cubran los
resultados de la regla y que los resultados de prueba declarados tengan evidencia.

### II. Evaluación determinista y reproducible

El motor de reglas debe decidir el estado por evento y regla a partir de entradas
congeladas. El snapshot debe conservar entradas minimizadas, referencias de evidencia,
cobertura, hashes, versiones de reglas y salidas de extracción utilizadas. Las
recomendaciones de IA deben quedar separadas del estado calculado y carecer de permisos
para alterarlo. La evidencia insuficiente, conflictiva o con cobertura incompleta debe
producir `INDETERMINADO` cuando impida decidir. Una posible inconsistencia es un
hallazgo preliminar.

El motor debe aplicar la precedencia definida explícitamente en las reglas vigentes.
Si dos reglas aplicables entran en conflicto sin precedencia definida, debe registrar
`INDETERMINADO`, identificar las reglas y la evidencia del conflicto y remitir el caso a
revisión humana.

**Comprobación.** Verificar la integridad del snapshot y reejecutar RF-11 con el LLM
deshabilitado y las mismas versiones. Comparar estados y referencias de evidencia.
Comprobar con RF-01, RF-04 y RF-07 el tratamiento de ambigüedad, excepciones pendientes
y cobertura insuficiente. Probar un conflicto con precedencia explícita y otro sin ella.
Verificar que el primero siga el orden publicado y que el segundo quede registrado como
`INDETERMINADO` y se remita a revisión humana.

### III. Evidencia verificable o abstención de IA

Cada afirmación crítica de una recomendación y cada dato extraído que se dé por válido
deben remitir a evidencia pertinente que un revisor pueda localizar y comprobar. La
referencia debe identificar fuente, versión cuando aplique y fragmento o localizador.
Si falta soporte o existen fuentes en conflicto que impiden sustentar la afirmación, la
IA debe abstenerse, indicar el motivo y dejar el dato como desconocido cuando corresponda.
Los documentos recuperados se deben tratar como datos. La IA tiene prohibido emitir
decisiones jurídicas, sancionar o atribuir culpabilidad.

**Comprobación.** Revisar 30 casos conforme a RNF-07, incluidos documentos ilegibles,
fuentes ausentes y casos ambiguos de RF-02 y RF-08. Verificar en la fuente cada cita.
El criterio de aceptación es 100 % de afirmaciones críticas con cita comprobable o
abstención y cero decisiones jurídicas automáticas.

### IV. Revisión humana de hallazgos y excepciones

Solo un auditor autorizado de la organización puede decidir la disposición y el riesgo
final de un hallazgo. Al cerrarlo debe registrar la decisión, el motivo, el actor, la
fecha y la evidencia considerada en un historial de solo adición. El responsable de
políticas aprueba las excepciones y registra su justificación, evidencia, alcance y
vigencia antes de que el motor pueda aplicarlas.

**Comprobación.** Probar con RF-10 un cierre autorizado y verificar que el historial
conserve todos los campos requeridos. Comprobar el rechazo de cierres sin autorización
o con registro incompleto. Verificar con RF-04 que una excepción pendiente no se aplique
y que una aprobada solo se aplique dentro del alcance y la vigencia registrados.

### V. Integraciones de solo lectura

Los conectores de ERP, CRM, POS y fuentes documentales deben usar permisos de solo
lectura. Deben limitarse a las operaciones de lectura documentadas y a los campos
necesarios para la auditoría. El sistema debe registrar el intervalo
consultado, cobertura y errores de extracción. Las escrituras en los sistemas de origen
deben quedar bloqueadas, incluso al revisar o cerrar un hallazgo.

**Comprobación.** Contrastar los permisos, las operaciones MCP habilitadas y los campos
solicitados con la documentación y las necesidades de la auditoría. Comprobar las
10 denegaciones de escritura de RNF-06 y reproducir una consulta paginada incompleta
según RF-03 para verificar el registro de cobertura.

### VI. Datos sintéticos y protección de datos personales

Los ejemplos, pruebas, demostraciones y evidencias de desarrollo deben usar datos
sintéticos. Git, los prompts y los logs deben estar libres de datos personales crudos
y credenciales. El tratamiento autorizado debe minimizar los datos, seudonimizar los
identificadores y restringir el acceso por organización y rol. Estos controles aplican
también a los paquetes de auditoría exportados. La retención debe ser configurable.
El diseño detallado debe definir los plazos de retención de evidencias, snapshots y logs.

**Comprobación.** Revisar la procedencia de los datos de prueba y examinar el diff,
los prompts, los logs y un paquete exportado. Ejecutar RF-12 y los 20 intentos cruzados
de RNF-06. Todos deben ser denegados y la revisión debe encontrar cero identificadores
crudos o secretos en las trazas y prompts de prueba. Verificar que el diseño establezca
un plazo para cada tipo de registro y comprobar con datos sintéticos que el sistema
respete los plazos configurados.

### VII. Registro y revisión de cambios generados con IA

El equipo debe revisar en conjunto y en tiempo real, durante la implementación, todo
cambio de código o configuración generado total o parcialmente con IA. La revisión es
colectiva y se realiza sin asignaciones individuales ni turnos. La bitácora GenAI debe
identificar los cambios revisados, la fecha, su propósito, la herramienta o modelo
cuando esté disponible, las correcciones acordadas y las comprobaciones realizadas por
el equipo con sus resultados. La entrada debe enlazarse desde el registro del cambio
y excluir datos personales y secretos.

**Comprobación.** Contrastar el diff con la entrada de bitácora y comprobar que consten
la revisión conjunta durante la implementación, las correcciones acordadas y los
resultados de las comprobaciones efectuadas por el equipo.

## Alcance y fuentes

HuellaData audita retrospectivamente eventos de tratamiento de datos personales y
presenta hallazgos explicables para revisión humana. La línea base disponible es
documental. Los criterios de prueba de esta constitución se aplicarán al comportamiento
implementado y su ejecución se registrará cuando exista evidencia.

- [Propósito y validación del repositorio](../../README.md)
- [Dominio](../../docs/specs/dominio.md), [reglas](../../docs/specs/reglas.md) y
  [requisitos](../../docs/specs/requisitos.md)
- [Gherkin funcional](../../docs/specs/features/funcionales.feature),
  [Gherkin no funcional](../../docs/specs/features/no-funcionales.feature) y
  [RTM](../../docs/specs/rtm.csv)
- [Bitácora GenAI](../../docs/specs/prompt-logbook.md)

## Flujo de cambios

Cada propuesta debe identificar los principios, requisitos y reglas afectados, y enlazar
los escenarios y las pruebas correspondientes. En la revisión se deben distinguir las
comprobaciones documentales, las pruebas ejecutadas y las verificaciones pendientes.
Antes de integrar, el equipo debe registrar la decisión de revisión y resolver con
evidencia los incumplimientos aplicables. Para los cambios asistidos por IA, el registro
de la revisión conjunta debe quedar en la bitácora según el principio VII.

## Gobernanza

El equipo ratificó los siete principios el 2026-12-04. La constitución rige la revisión de cambios del proyecto. Toda
enmienda debe describir motivo, principios afectados, impacto sobre los documentos y
controles existentes y, si aplica, la transición. El equipo debe aprobarla y dejar
constancia de la decisión, fecha y versión. Se incrementa la versión mayor para cambios
incompatibles, la menor para principios nuevos o ampliaciones sustantivas compatibles,
y la de parche para aclaraciones sin cambio de obligaciones.

**Pendientes de validación y diseño**

- Validar con un especialista los conflictos de reglas cuya precedencia no esté definida.
  Cuando se produzca una decisión, registrar las reglas y versiones afectadas, la decisión,
  su justificación y la fecha, y enlazar el registro del conflicto.
- Definir en el diseño detallado los plazos configurables de retención de evidencias,
  snapshots y logs.

**Versión** 0.1.0 · **Ratificación** 2026-12-04 · **Última actualización** 2026-12-04
