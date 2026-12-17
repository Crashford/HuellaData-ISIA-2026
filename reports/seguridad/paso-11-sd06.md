# Paso 11 · SD-06 · Roles PostgreSQL por función

**Revisión** · Rama `entregable-3`, base `bc71ea7bf86a9b5f7326b8412cd7ed5898e664d4`, más los cambios locales de H-01, Paso 10 y SD-06. El ensayo usó dos proyectos Compose desechables, cada uno con su propio volumen y credenciales sintéticas. El proveedor externo quedó deshabilitado. Compose recibió un archivo de entorno temporal vacío y cuentas de prueba inyectadas en el proceso.

## Antes y después

| Evidencia | Antes | Después |
| --- | --- | --- |
| Configuración versionada | **Estática.** El ancla de `HUELLADATA_DB_USER` en `bc71ea7:compose.yaml` alimentaba `POSTGRES_USER` y el `PGUSER` compartido por migraciones, API y worker. | **Configuración.** Inicialización y `roles-db` usan el principal inicial. Cada servicio posterior recibe su propia conexión. Solo `roles-db` recibe las tres credenciales nuevas para crearlas. [Compose](../../compose.yaml) |
| Identidades y permisos efectivos | **Ejecutada con el Compose anterior.** Las conexiones de migraciones, API y worker devolvieron `sd06_inicial`. | **Ejecutada.** En ambos volúmenes se observaron `sd06_inicial`, `sd06_migrador`, `sd06_api` y `sd06_worker`. El migrador pudo crear un objeto de prueba y actualizar el registro en una transacción revertida. API y worker obtuvieron siete denegaciones `42501` cada uno por volumen. |
| Diferencia funcional | El principal común inicializaba la base y se usaba en todos los servicios. | **Ejecutada.** La API pudo leer el actor de sesión y recibió `42501` al intentar actualizar `auditorias.estado`. El worker pudo actualizar esa columna y recibió `42501` al intentar leer sesiones o cambiar el estado de un hallazgo. |
| Flujo real | Un recorrido de referencia sembró auditoría, trazas, hallazgo, revisión y recomendación en el volumen existente. | **Ejecutada.** Con cada par de credenciales de ejecución se verificaron rechazo `401`, aceptación `202` idempotente, worker en `COMPLETADA_PARCIAL` con tres evaluaciones, P2 con coincidencia, P3 con doble local y cierre `201`. |
| Incorporación al volumen existente | Se conservó el volumen con una auditoría procesada con el Compose anterior y las migraciones 001–010. | **Ejecutada.** Huellas iguales antes y después para las 16 tablas de aplicación, el registro de migraciones y el estado de la secuencia, antes de sembrar la segunda auditoría. Cero migraciones nuevas en el volumen existente. |

SD-06 pasa a **completo**. La matriz candidata queda en **15/15**. El acumulado de 18 IDs es **15 completos, 1 parcial, 0 fallidos y 2 bloqueados**. El acumulado incorpora la evidencia del Paso 10 para los otros controles. SD-17 permanece parcial y SD-15 y SD-16 están bloqueados.

La regresión backend descubrió 72 casos en **88,595 s**, con **71 aprobados, 0 fallidos y 1 omitido**. T029 requiere Gemini real. El arnés usó Python 3.12.16. Se retiraron los dos volúmenes al terminar. [Salida filtrada por caso](paso-11-ejecucion.txt)

El comando de compatibilidad `& ./reports/seguridad/reproducir-sd10.ps1 -Proyecto huelladata-e3-sd10-compat-sd06` confirmó SD-14 con las cuentas separadas y dio 71 aprobados, 0 fallidos y 1 omitido en 84,552 s. `python tools/check_specs.py` validó 19 requisitos y 19 filas RTM. `python -m unittest discover -s tests -v` aprobó seis pruebas documentales. Ambos perfiles Compose de carga pasaron `config --quiet`. Sus guías usan el migrador para preparar sesiones y consultar datos sintéticos. Las cifras de rendimiento publicadas corresponden a sus ensayos previos.

## Matriz de permisos

Las concesiones se definen en [`roles_db.py`](../../backend/src/roles_db.py). El aprovisionamiento y la aplicación de permisos usan el bloqueo del migrador. Se mantienen intactos los diez archivos SQL con sus hashes originales. El migrador tiene propiedad de las tablas, control del registro y de la secuencia. Su permiso de crear esquemas se reutiliza para la regresión aislada. El principal inicial conserva administración del entorno local. API y worker reciben `CONNECT` en la base dedicada y `USAGE` en `public`, sin membresía en los roles privilegiados ni permiso para crear objetos de aplicación.

| Objeto o grupo | API | Worker | Consulta o uso |
| --- | --- | --- | --- |
| `sesiones` | `SELECT` en las cinco columnas de autenticación y vigencia | — | La sesión se provisiona como tarea de confianza con el migrador. [Seguridad](../../backend/src/seguridad.py) |
| `auditorias` | `SELECT`, `INSERT`, `UPDATE(terminada_en)` | `SELECT`, `UPDATE(estado, terminada_en)` | Aceptación, consulta, finalización y bloqueo de auditoría durante P2. [Trabajos](../../backend/src/auditoria/trabajos.py) · [Agente](../../backend/src/auditoria/agente.py) · [Reproducción](../../backend/src/auditoria/reproduccion.py) |
| `trabajos_auditoria` | `INSERT(org_id, auditoria_id)` | `SELECT`, `UPDATE` de intento, generación, ejecución, arrendamiento y disponibilidad | Encolado, reclamo con bloqueo, reintento y finalización. [Trabajos](../../backend/src/auditoria/trabajos.py) |
| `outbox_auditoria` | `INSERT` | `SELECT`, `INSERT`, `UPDATE(entregado_en)` | Eventos de aceptación y cierre, y entrega de finalización al proyector. [Outbox](../../backend/src/auditoria/outbox.py) |
| `coberturas` | `SELECT` en las columnas usadas por consulta y vigencia del paquete | `SELECT`, `INSERT`, `UPDATE` de progreso, cursor, intentos, error, ítems y fallos consecutivos | Captura y lectura de cobertura. [Rutas](../../backend/src/auditoria/rutas.py) · [Paquete](../../backend/src/auditoria/paquete.py) · [Captura](../../backend/src/integraciones/cobertura.py) |
| `eventos_ejecucion` | `SELECT`, `INSERT` | `SELECT`, `INSERT` | Lectura y escritura de trazas P1, P2 y P3. [Registro](../../backend/src/auditoria/registro.py) |
| `snapshots_auditoria`, `evaluaciones_auditoria` | `SELECT` | `SELECT`, `INSERT` | Sellado, evaluación, consulta y reproducción. [Snapshots](../../backend/src/auditoria/snapshot.py) |
| `reproducciones_auditoria` | `INSERT` | — | Resultado de reproducción. [Reproducción](../../backend/src/auditoria/reproduccion.py) |
| `finalizaciones_procesadas` | — | `SELECT(evento_id)`, `INSERT(evento_id)` | Acuse idempotente en proyección. [Revisión](../../backend/src/hallazgos/revision.py) |
| `hallazgos` | `SELECT`, `UPDATE(estado, version)` | `SELECT(evaluacion_id)`, `INSERT(org_id, auditoria_id, evaluacion_id)` | El worker proyecta y la API registra decisiones. [Revisión](../../backend/src/hallazgos/revision.py) |
| `revisiones_hallazgo`, `outbox_hallazgos` | `SELECT` e `INSERT` en revisiones, solo `INSERT` en outbox | — | Revisión humana y notificación de la decisión. [Revisión](../../backend/src/hallazgos/revision.py) |
| `corpus_versiones`, `corpus_fragmentos` | `SELECT` | — | Recuperación P3. Publicación bajo identidad de mantenimiento. [Corpus](../../backend/src/cumplimiento/corpus.py) |
| `recomendaciones_hallazgo` | `SELECT`, `INSERT` | — | P3 escribe y lee recomendaciones. PostgreSQL genera la identidad implícita. [Recomendaciones](../../backend/src/hallazgos/recomendaciones.py) |
| Secuencia de recomendaciones, `migraciones` | — | — | Se verificaron la denegación de `nextval` directo y del acceso al registro. El recorrido P3 comprobó una inserción con generación implícita. |

PostgreSQL 16 exige `UPDATE` en al menos una columna para `SELECT … FOR UPDATE`. La concesión de P2 se limita a `terminada_en`, lo que permite a la cuenta API modificar esa columna directamente si se usa fuera del flujo HTTP. SD-06 separa funciones SQL. El ámbito por organización sigue en la aplicación. [Bloqueos de filas en PostgreSQL 16](https://www.postgresql.org/docs/16/sql-select.html#SQL-FOR-UPDATE-SHARE)

## Reproducción

Desde la raíz en PowerShell:

```powershell
git rev-parse HEAD
git diff --exit-code HEAD -- backend/migrations
& ./reports/seguridad/reproducir-sd06.ps1 -Proyecto huelladata-e3-sd06-bc71ea7-01
git diff --check
```

El [orquestador](reproducir-sd06.ps1) rechaza proyectos preexistentes, carga el Compose histórico mediante `git show`, prueba las dos rutas de arranque y retira sus propios volúmenes al terminar. El [verificador](verificar-sd06.py) usa las conexiones de los servicios y acota el sondeo del worker a 35 s. P1, P2, la consulta del historial P3 y el cierre usan HTTP real. La generación P3 ejecuta el servicio con la conexión de la API y un doble local de inferencia. Las pruebas de regresión usan el migrador porque crean y descartan esquemas por caso. Las comprobaciones SD-06 usan los permisos de las cuentas de ejecución. Consulta [la guía de arranque y cambio de roles](../../README.md#incorporar-los-roles-a-un-volumen-existente).
