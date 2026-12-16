# Guía de relevo · HuellaData · Entregable 3

**Corte del relevo:** 15 de diciembre de 2026 (Bogotá). **Fecha límite indicada en el taller:** el mismo día, antes de las 23:59 COT, por Google Classroom.

## 1. Punto de partida para otro integrante

HuellaData audita el tratamiento de datos personales. El prototipo combina una API en Python, PostgreSQL, un worker que procesa auditorías, fuentes sintéticas CRM/documental consultadas mediante MCP y un componente de recomendaciones con Gemini. El trabajo de la Entrega 3 busca verificar tanto el producto como la calidad del código y las pruebas producidas con IA. Consulte [el README](../README.md), [los Gherkin](specs/features/) y [la especificación del prototipo](../specs/001-prototipo-auditoria/spec.md).

- Rama: `entregable-3`. Línea base del diagnóstico: `13d5927`. Revisión local que reúne P1 y los ensayos API: `a7c43c4ca18153efc4f3b8ba527350b023ddef54`. La respuesta inicial de slave describía un diff local. Al preparar este relevo, la referencia local de la rama ya apuntaba a ese commit.
- Antes de asumir una tarea, confirme que puede ver ese commit y los archivos enlazados. Desde la raíz, ejecute `git status --short --branch`, `git log -1 --oneline` y `git show --stat a7c43c4`. Si el commit falta en su copia, coordine con quien tenga la rama local para compartirlo en la rama del equipo. El estado del remoto y del tag final queda por verificar.
- La [bitácora](../skills/bitacora-entregable-3.md) reúne los comandos, las decisiones y la evidencia de cada paso. Agréguenle una entrada por bloque y conserven los resultados de ejecución anteriores. Si se repite un ensayo, guarden las muestras en otro directorio.
- Flujo acordado: Master entrega un prompt acotado; un integrante lo ejecuta con slave; slave devuelve archivos, comandos, resultados y pendientes; Master revisa la evidencia antes de avanzar. Registren por separado la revisión asistida por IA y la confirmación de un integrante del equipo. Ningún bloque pasa por revisión humana hasta que alguien del equipo la haga y la documente.

## 2. Qué se hizo y qué evidencia queda

| Paso | Resultado y alcance | Evidencia |
|---|---|---|
| 1. Diagnóstico | 6/6 pruebas documentales. Backend: 63 aprobadas y 1 omitida (T029, Gemini real). Gherkin: 6 cubiertos, 9 parciales y 4 sin cobertura, de 19. En `backend/src`, Coverage.py midió 91,59 % de sentencias, 76,36 % de ramas y 88,54 % combinado. | [Paso 1 de la bitácora](../skills/bitacora-entregable-3.md#paso-1--diagnóstico-de-la-línea-base) |
| 2. Aceptación funcional P1 | RF-03 (CRM parcial tras agotar reintentos y conjunto exacto de eventos), RF-04 (excepción pendiente sin autorización), RF-05 (evidencias exactas del CRM y la autorización), RF-06 (revocación a las 12:00 UTC) y RF-10 (cierre humano sin escribir en fuentes). Slave reportó 5/5 casos dirigidos y 66 aprobados, 0 fallidos y 1 omitido en backend, con PostgreSQL aislado y sin Gemini. Master revisó las aserciones por lectura del código. Falta confirmación humana. | [Paso 2 de la bitácora](../skills/bitacora-entregable-3.md#paso-2--aceptación-determinista-de-p1) |
| 3. Ensayos API | RNF-01: 12 000/12 000 éxitos a 20 RPS, P95 56,09 ms, P99 79,28 ms, sin timeouts. RNF-03: 13 200 envíos a 22 RPS, 13 160 éxitos (21,93/s), 0 % de 5xx sobre respuestas con código y 40 timeouts sin código. Ambos cumplieron los umbrales del perfil local. | [Reporte y muestras](../reports/carga/reporte.md) · [Cómo reproducir](../tools/carga/README.md) |

El relevo comprobó que ambas muestras comprimidas están disponibles, contienen 12 000 y 13 200 registros respectivamente y coinciden con los SHA-256 del reporte. Los ensayos duraron 600 s cada uno, con mezcla 40 % estado de auditoría, 40 % trazas y 20 % encolado, PostgreSQL aislado, dos workers, cuotas agregadas de 4 CPU y 8 GiB en una VM compartida y Gemini deshabilitado. Los 40 timeouts de RNF-03 se concentraron aproximadamente entre los segundos 65 y 69. Su causa sigue abierta. Las respuestas `202` miden aceptación. La cola acumuló trabajos y este ensayo no permite calcular el tiempo de auditoría de RNF-02.

Las cifras de cobertura de código corresponden al Paso 1. Para el informe falta adoptar una métrica explícita para el umbral del 80 % y repetir la medición final en el mismo alcance y con instrumentación de subprocesos. Mantengan separados el porcentaje de sentencias, el de ramas y el número de escenarios Gherkin verificados. El 91,59 % inicial supera el mínimo si se adopta cobertura de sentencias sobre `backend/src`. La cobertura de ramas inicial sigue por debajo.

## 3. Cómo continuar

### Siguiente bloque en el flujo Master–slave · RNF-02

1. Leer [el requisito](specs/requisitos.md), [el escenario](specs/features/no-funcionales.feature) y [las herramientas de carga existentes](../tools/carga/README.md). Verificar si el flujo actual ejecuta extracción documental con trazabilidad o si consume autorizaciones sintéticas ya estructuradas. El Paso 1 dejó esa capacidad pendiente.
2. Preparar el perfil de **30 auditorías, 100 eventos por auditoría, hasta 20 documentos de dos páginas y dos workers**. Definir la cadencia, las versiones, los datos de entrada, la política de fallos y timeouts, y la forma de asociar cada `202` con el estado terminal del mismo ID.
3. Medir desde aceptación hasta estado terminal, guardar muestras por auditoría y calcular el percentil por rango más cercano. Metas: **P95 ≤ 90 s y P99 ≤ 180 s**. Informar estados terminales, fallos, timeouts y casos pendientes. Si la extracción o cualquier otra parte del perfil está ausente, guardar el ensayo como evidencia parcial y dejar la aceptación formal pendiente.
4. Entregar script, instrucciones, resultados crudos y reporte compacto enlazado desde la bitácora. Registrar los resultados medidos y los puntos que solo se estimaron o quedaron pendientes.

**Gemini.** La clave no es necesaria para reproducir P1 ni RNF-01/RNF-03. Se necesita para correr T029 y otros ensayos que llamen al proveedor real, o para el juez si el equipo elige Gemini. El equipo debe configurar `GEMINI_API_KEY` y `GEMINI_MODEL` por el mecanismo local documentado en el README. Usen datos sintéticos y guarden identificadores de corrida y métricas en la evidencia, sin incluir credenciales.

### Bloques pendientes y trabajo compatible entre integrantes

| Bloque | Primera acción y criterio de cierre |
|---|---|
| Pruebas del sistema y cobertura | Además de RNF-02, revisar RF-02 (extracción de fecha ilegible y referencia documental), RNF-05 (recuperación ≤ 300 s con tiempos de referencia, sin pérdida ni duplicados), RNF-06 (privacidad) y RNF-07 (calidad IA). Acordar y documentar si la unidad de la muestra de RNF-07 son 30 casos o 30 afirmaciones críticas, porque las dos fuentes difieren. RNF-04 exige un mes de sondas cada minuto; si ese historial no existe para la entrega, documentar la limitación y cualquier prueba corta como evidencia parcial. Automatizar y guardar la medición final del 80 %. |
| Golden Dataset y grader determinista | Crear `evals/` con ≥ 20 tareas propias de HuellaData y criterios exactos. Incluir tareas de reglas de negocio, mantenimiento, pruebas de borde y refactorización. Implementar un comando que ejecute las verificaciones aplicables de compilación, lint, arquitectura por capas, pruebas y esquemas o contratos, y emita resultados por control y artefacto. Guardar un reporte reproducible con el denominador de la tasa de aprobación. |
| LLM-as-a-Judge | Definir una rúbrica con escala y criterios observables para calidad, legibilidad, casos borde y pruebas engañosas. Pedir al equipo que califique una muestra de artefactos de referencia. Comparar ese resultado con el juez, registrar coincidencias y desacuerdos y reportar tamaño de muestra y rúbrica aplicada. Depende de tener tareas y artefactos evaluables. |
| Seguridad | Modelar al menos cuatro vectores aplicables con STRIDE u OWASP y documentar el flujo, impacto, control y evidencia. Revisar código, configuración y dependencias. Preparar al menos 15 comprobaciones defensivas de controles como autorización, aislamiento, validación, integridad y protección de secretos, con datos sintéticos y en entorno local. Conservar una referencia reproducible del estado previo y volver a verificar los controles tras cada remediación. La matriz debe distinguir los controles que ya funcionaban de los que requirieron un cambio. |
| Skills y revisión humana | Crear dos Skills nuevas en `skills/`, distintas de las previas, sobre verificación de casos borde y evaluación de código o auditoría. Conservar ejemplos reales de defectos o aserciones insuficientes, evidencia, corrección, ejecuciones y revisión humana. Las cinco brechas del Paso 2 son candidatas documentadas para revisión del equipo. |
| Informe y entrega | Completar datos del grupo, reparto de roles y enlace a la rama y al tag. Actualizar el README con arranque en un comando y pasos para pruebas, seguridad y evals. Revisar que la suite quede accesible según el requisito de `/tests`: hoy las pruebas documentales están en `tests/` y la suite de backend en `backend/tests/`. Resolver y documentar ese requisito antes de cerrar la entrega. Verificar el repositorio público, la rama exacta `entregable-3`, el release/tag `v1.0.0` y que el tag apunte a la revisión evaluada. |

Mientras una persona prepara RNF-02, otras pueden empezar el Golden Dataset, el modelado de amenazas y la revisión humana de P1. Acuerden quién escribe cada carpeta y dejen un enlace a cada revisión desde la bitácora. Antes de cerrar un bloque, anoten el commit, el comando, el resultado y quién verificó la evidencia.

## 4. Armar el PDF y enviar

Entregar un solo archivo `grupo-X-e3.pdf` de **máximo 25 páginas** y la URL del repositorio en Google Classroom. El taller pide que lo envíe un solo integrante. Mantengan las seis secciones exactas:

1. **Equipo y Roles** — Número de grupo, nombres, correos institucionales y componente liderado por cada persona.
2. **Resumen de Evolución y Estado Final del Sistema** — Proyecto, cambios sobre la Entrega 2 y enlace directo a la rama y al tag.
3. **Estrategia de Pruebas y Pipeline de Evals del Desarrollo** — Cobertura final, diseño del dataset, ambos graders, tasa de aprobación, P95/P99 y calibración del juez.
4. **Modelado de Amenazas y Seguridad del Código Generado** — Cuatro vectores, hallazgos, remediaciones y tabla antes/después de las 15 comprobaciones.
5. **Construcción Asistida por IA y Revisión Humana** — Las dos Skills nuevas y ejemplos reales revisados y corregidos por el equipo.
6. **Balance Final, Limitaciones de la IA y Lecciones Aprendidas** — Balance de las tres entregas, aportes, deuda o riesgos observados y prácticas recomendadas.

En las tablas del informe, identifiquen qué se midió, sobre qué revisión y bajo qué condiciones. Para los pendientes, indiquen la evidencia faltante en vez de asignar un veredicto de cumplimiento.
