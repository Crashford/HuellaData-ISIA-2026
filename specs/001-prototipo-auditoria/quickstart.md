# Guía de validación de P1, P2 y P3

## Validación disponible en el repositorio

Desde la raíz, con Python 3.11 o posterior:

```powershell
python tools/check_specs.py
python -m unittest discover -s tests -v
```

Estos comandos verifican la línea base documental. La evidencia de P1 y el recorrido integrado previsto se registran por separado.

## Arranque y persistencia de la base del prototipo (T002)

Verificación local del 2026-12-07 con Docker Compose, proyecto `huelladata-t002`.
Para repetir el arranque, completar `HUELLADATA_DB_NAME`, `HUELLADATA_DB_USER`
y `HUELLADATA_DB_PASSWORD` en el `.env` de la raíz según el [README](../../README.md#arranque-local-con-docker-compose).
Conservar los valores de inicialización al reiniciar con el volumen existente.

```powershell
docker compose -p huelladata-t002 up -d --build --wait
docker compose -p huelladata-t002 ps
docker compose -p huelladata-t002 exec -T frontend npm run build
docker compose -p huelladata-t002 restart postgres api worker frontend
```

| Comprobación ejecutada | Resultado |
| --- | --- |
| API `http://127.0.0.1:18000/health` y proxy del frontend `http://127.0.0.1:15173/api/health` | Ambos respondieron con PostgreSQL disponible antes y después del reinicio. |
| Frontend `http://127.0.0.1:15173/` y compilación `npm run build` | HTTP 200 y compilación de Vite exitosa. |
| Conexión del worker | Una sesión `huelladata-worker` en `pg_stat_activity` antes y después del reinicio. |
| Reinicio de PostgreSQL, API, worker y frontend | Los cuatro contenedores mostraron una nueva hora de inicio. |
| Persistencia | Se insertó una fila sintética en `t002_probe` por la conexión PostgreSQL del contenedor de API. Tras reiniciar los cuatro servicios, una nueva conexión desde ese contenedor leyó el mismo identificador y el mismo valor. |

El proyecto de prueba conserva su volumen de PostgreSQL y queda disponible para
revisión.

## Evidencia de P1 · 2026-12-08

Base de trabajo `4837b2b43cfcc437d9610c48569d04c6803ba4db`. Se verificó el bloque
con PostgreSQL 16 en un proyecto Docker Compose aislado, servidor MCP real por
stdio y el conjunto sintético A/B/C. La suite de backend obtuvo **39 de 39** y
las seis pruebas anteriormente pendientes por la conexión HTTP pasaron.

| Comprobación | Resultado observado |
| --- | --- |
| Acceso a la solicitud y al ámbito | `401` sin sesión, `403` con rol insuficiente y `404` uniforme en consultas y revisión para recursos ajenos o inexistentes. |
| Solicitud repetida y conflicto (T011) | `202` y `Location` tras persistir el trabajo. El mismo contenido y su variante canónica devolvieron el mismo ID. Una petición distinta con la misma clave devolvió `409 CLAVE_REUTILIZADA`. |
| Traza HTTP | Hitos ordenados y páginas sin solapamiento. MCP `2025-11-25` mostró `tools/list` y `tools/call` para `listar_eventos` y `consultar_historial`. |
| Recorrido de A, B y C | A devolvió `SIN_HALLAZGO`, B `POSIBLE_INCONSISTENCIA` y C `INDETERMINADO`. La observación `COBERTURA_PARCIAL` y C referenciaron el mismo registro documental `NO_DISPONIBLE` de `T-SIM-003`. |
| Revisión humana (T012/T014) | B mantuvo `riesgoPreliminar: MEDIO` en GET antes y después del cierre. A y C omitieron el campo. Una revisión aceptó la omisión de riesgo final y acción. Otra conservó decisión, actor, fecha UTC, motivo, evidencia, riesgo final y acción. Dos cierres con la misma versión devolvieron `201` y `409` y dejaron una sola revisión. |
| Aplicación (T015) | Vite compiló el frontend. Desde Chrome, el auditor solicitó la auditoría, siguió la observación de C hasta la cobertura usada por el motor y cerró B. El historial mostró el riesgo final y la acción propuesta con el riesgo preliminar conservado en la evaluación. |

Para repetir la prueba de P1, arrancar los servicios de T002 y crear una sesión
sintética efímera desde el servidor. Introducir el token únicamente en el
formulario de acceso del entorno local.

```powershell
@'
from datetime import UTC, datetime, timedelta
from src.seguridad import Sesion, crear_sesion
print(crear_sesion(Sesion("auditor-demo-p1", "ORG-SIM", "AUDITOR"), datetime.now(UTC) + timedelta(minutes=10)))
'@ | docker compose run --rm -T --no-deps migraciones python -
```

La vista trae seleccionado el intervalo del fixture. Tras solicitar, esperar
`COMPLETADA_PARCIAL`. En **Traza de ejecución**, abrir **Ver cobertura
referenciada** desde `COBERTURA_PARCIAL` y cotejar el ID con el vínculo de C en
**Evaluaciones**. Para P1 aislada, cerrar B con motivo y evidencia desde
**Hallazgos y revisión humana** y revisar el historial. En la demostración
integrada, el cierre sigue al final de P3.

### Ensayo funcional de recuperación (T016)

Ejecutar `python -m unittest discover -s tests -v` desde `backend/` con las
dependencias de prueba instaladas y las variables `PG*` apuntando a PostgreSQL
de prueba. Cada prueba crea su esquema aislado. Los cortes se ejecutan en un
proceso del worker y el proceso de reemplazo usa la misma base.

| Corte controlado | Evidencia al reiniciar |
| --- | --- |
| Solicitud confirmada antes de reclamar el trabajo | Se conservó el mismo ID y el worker tomó la solicitud durable. |
| Primera página de CRM confirmada | Se conservaron la referencia de cobertura y la primera página. MCP continuó con el cursor confirmado y la cobertura quedó completa con dos páginas. |
| Snapshot confirmado antes de evaluar | Se conservó el ID y el digest del snapshot. La nueva generación evaluó con las entradas selladas y sin llamadas MCP después del sello. |
| Evaluaciones y proyección confirmadas antes del acuse de outbox | La entrega repetida conservó las evaluaciones y el ID del único hallazgo. El nuevo worker confirmó el acuse. |

En los cuatro casos quedaron tres evaluaciones únicas por evento y regla y un
hallazgo correspondiente a B. El ensayo representó el vencimiento del
arrendamiento mediante PostgreSQL de prueba y redujo las pausas del caso C.
Quedan pendientes las mediciones operativas de RNF-05 y la aprobación de su
entorno y alcance.

## Evidencia de P2 · 2026-12-08

Se reutilizó una auditoría A/B/C de P1 ejecutada con MCP real y fuentes
sintéticas. P2 usó las entradas, cobertura y reglas del snapshot sellado con
el motor 1. La comparación conservó los estados y las referencias de
evidencia y cobertura de los tres casos. La ejecución registró un solo
`MOTOR_EJECUTADO` en P2 con la versión y la referencia de comparación.
Se bloquearon las lecturas de fuentes, MCP y salidas de red de la prueba.
También se ejecutó con los módulos de RAG y Gemini indisponibles. El hallazgo
B siguió `EN_REVISION` y su historial se mantuvo íntegro.

| Comprobación HTTP | Resultado observado |
| --- | --- |
| Paquete íntegro de la auditoría | `200`, `coincide: true`. A quedó `SIN_HALLAZGO`, B `POSIBLE_INCONSISTENCIA` y C `INDETERMINADO`. |
| Contenido modificado y digest recalculado por el cliente | `422 PAQUETE_ALTERADO`. También se rechazaron IDs y esquemas distintos de los retenidos. |
| Versión original requerida indisponible | `409 VERSION_NO_DISPONIBLE` para un registro histórico íntegro cuya versión no se puede ejecutar. |
| Exportación y reproducción en el instante de vencimiento | `410 PAQUETE_EXPIRADO`, con el snapshot y la evidencia aún guardados. Se comprobó el vencimiento del snapshot y el vencimiento anterior de una evidencia, con reloj controlado. |
| Original con referencias distintas | `200`, `coincide: false`, y las referencias originales permanecieron intactas. |

Pasaron **45 pruebas de backend**, incluidas las 39 regresiones de P1 y
las seis pruebas nuevas de P2. Para repetir la comprobación HTTP y de
integración, ejecutar desde `backend/` con PostgreSQL de prueba:

```powershell
python -m unittest discover -s tests -v
```

En la aplicación, conservar B abierto y usar **Exportar paquete JSON** y
**Reproducir paquete exportado** desde la auditoría finalizada. Cotejar ambas
columnas de la comparación y la entrada P2 en la traza. Revisar que B conserva
estado e historial antes de seguir al recorrido integrado. El ensayo en
Chrome comprobó la descarga del JSON, las tres filas idénticas con sus
referencias y el historial de B abierto tras la reproducción. Vite compiló
el frontend.

## Preparación de la demostración

Iniciar la API y un worker con una base persistente. Cargar los tres casos de la [especificación](spec.md), una organización adicional para probar aislamiento, dos roles de prueba y la política versionada. Habilitar el fallo documental selectivo para C. Iniciar el servidor MCP con los adaptadores sintéticos, preparar el índice RAG con las dos versiones autorizadas de prueba y habilitar un modelo GenAI capaz de devolver una salida estructurada. Usar los cuerpos y estados del [contrato HTTP](contracts/api.md).

## Prueba de extremo a extremo

Conservar el ID de auditoría, los IDs de ejecución P2/P3 y las observaciones siguientes en la evidencia de aceptación. La prueba examina trazas emitidas durante la ejecución y coteja las salidas en la vista del auditor.

1. Con el auditor de la organización de prueba, solicitar la auditoría para el intervalo de los casos A, B y C. Confirmar `202` con referencia. Enviar dos veces en paralelo la misma clave y verificar un solo ID y trabajo. Cambiar el intervalo con la misma clave y esperar `409`.
2. Consultar la ejecución hasta su estado terminal. En la traza **del agente servidor**, verificar qué trabajo reclamó, qué lecturas coordinó, cómo trató el fallo de C y cuándo selló el snapshot y llamó al motor. En **MCP**, comprobar la versión negociada y solicitudes y respuestas de `tools/list` y `tools/call` para `listar_eventos` y `consultar_historial`. Cotejar los identificadores de esas llamadas con las etapas del agente. Verificar `COMPLETADA_PARCIAL` y los estados `SIN_HALLAZGO`, `POSIBLE_INCONSISTENCIA` e `INDETERMINADO`. Cotejar la evidencia, la regla versionada y la cobertura por ámbito de los tres casos.
3. Consultar los hallazgos. Conservar el ID de B y abrir su revisión con la versión esperada, motivo y referencias del resultado. Confirmar que B permanece `EN_REVISION` durante P2 y P3. La prueba aislada de P1 puede cerrar B en este paso.
4. Exportar el paquete de esa misma auditoría y enviarlo a reproducción. Comprobar coincidencia de estados y referencias para A, B y C y verificar cero invocaciones **MCP, RAG y GenAI** durante esa reproducción, mediante trazas y contadores de los puertos. Repetir con fuentes y modelo desconectados como control. Alterar un campo del snapshot y comprobar `422`. En ensayos controlados, simular ausencia de versión y expiración, y verificar `409` y `410`.
5. Solicitar una recomendación del mismo hallazgo B con el corpus `CORPUS-SIM@1`. Verificar que **RAG** ejecutó una búsqueda para B y devolvió el fragmento `POL-SIM-01@1#publicidad`, que exige verificar la autorización por finalidad antes de decidir la acción correctiva. Confirmar que el identificador y el texto de ese fragmento forman parte del contexto enviado al modelo. La traza de **GenAI** muestra la invocación real, modelo, versión y salida. Comprobar que la cita pertenezca a los fragmentos recuperados y que su extracto sea literal. El auditor lee la pauta y confirma que sustenta la acción propuesta para B. Repetir la inferencia real con `CORPUS-SIM@2`, que solo ofrece un glosario versionado que menciona publicidad sin aportar una pauta aplicable. Comprobar que se recupera y pasa al modelo, y que la API devuelve `201`, `ABSTENCION`, `SOPORTE_INSUFICIENTE` y `afirmaciones: []`. Ambas salidas se consultan mientras B sigue abierto y su estado de evaluación permanece `POSIBLE_INCONSISTENCIA`.
6. Tras consultar y revisar ambas salidas de P3, cerrar B mediante la revisión humana. Verificar decisión, motivo, actor, instante y evidencia. Intentar una nueva recomendación y comprobar `409 HALLAZGO_CERRADO`, sin nuevas llamadas RAG o GenAI. Consultar el historial y las salidas previas. En casos separados, probar cierre con versión previa, registro incompleto y acceso desde otra organización.

### Prueba controlada de una cita literal sin respaldo

Reusar B abierto y la recuperación real de `CORPUS-SIM@2`. En una prueba de integración, sustituir solo la salida del adaptador GenAI por una propuesta estructurada de la acción `VERIFICAR_AUTORIZACION_PUBLICIDAD` con una cita literal del glosario recuperado. Usar el mismo servicio de validación y publicación de P3. Esta prueba fuerza el intento de recomendación en cada ejecución. La demo conserva sus inferencias reales.

1. Confirmar que pasan los controles automáticos de pertenencia y literalidad.
2. Confirmar que el control de aplicabilidad falla. Los metadatos de esa versión clasifican el fragmento como glosario y carecen de una pauta que habilite la acción para la regla y finalidad de B.
3. Verificar que el único resultado persistido y visible sea `ABSTENCION`, con `SOPORTE_INSUFICIENTE` y sin acción, y que el resultado de evaluación de B se conserve. Como controles separados, una cita a un fragmento ajeno o un extracto alterado debe producir `CITAS_INVALIDAS`.
4. Contrastar manualmente los dos textos de prueba. El auditor documenta qué oración de la política respalda la acción y por qué la definición de glosario no la respalda. El cotejo literal no sustituye el juicio sobre el contenido.

### Demostración del registro de ejecución

Abrir `GET /auditorias/{id}/trazas` con el ID de P1. Paginar hasta recorrer la secuencia y comprobar que todos los eventos tienen `auditoria_id`, fecha y hora UTC, etapa, tipo, estado y origen. La siguiente tabla muestra los hitos esperados en orden relativo para la ejecución sin reinicios. Entre ellos pueden aparecer otras lecturas o intentos.

| Etapa | Hitos y comprobación |
| --- | --- |
| P1 · Inicio y lecturas | `TRABAJO_INICIADO` y `MCP_RESULTADO` por cada llamada. Para el último intento documental de C, comprobar el error `FUENTE_NO_DISPONIBLE`. |
| P1 · Observación del agente | `REINTENTOS_AGOTADOS` y `COBERTURA_PARCIAL` con origen `AGENTE`. Seguir la referencia de cobertura de C y mostrar al auditor «El repositorio documental no estuvo disponible para este caso». Cotejar la misma referencia en la evaluación `INDETERMINADO`. |
| P1 · Evaluación y fin | `SNAPSHOT_SELLADO`, `MOTOR_EJECUTADO` y `TRABAJO_FINALIZADO` con resultado de ejecución `COMPLETADA_PARCIAL`. Confirmar desde la evaluación que A y B conservan su cobertura completa. |
| P2 · Reproducción | `MOTOR_EJECUTADO` para la ejecución P2, con referencia a la comparación. Confirmar que las llamadas MCP, RAG y GenAI se limitan a las etapas que las usan. |
| P3 · Recomendación y abstención | Por cada ejecución P3, observar `RAG_RESULTADO` seguido de `GENAI_RESULTADO`. Para el corpus insuficiente, verificar `ABSTENCION` con `SOPORTE_INSUFICIENTE` y la observación `ABSTENCION_EVIDENCIA_INSUFICIENTE` enlazada a la salida validada. |

Consultar las decisiones humanas desde el historial del hallazgo, con actor, fecha, motivo y evidencias. Verificar que una observación del agente se pueda repetir con el mismo acuse y que el registro operativo conserve una sola fila. Inyectar marcadores ficticios de secreto, identificador crudo, prompt completo y documento completo en las entradas de prueba y comprobar que no aparecen en los logs persistidos ni en la vista. Verificar que se rechace la consulta de otra organización y que `registrar_evento` quede fuera del catálogo MCP.

## Prueba temprana de inferencia con Gemini

Gemini es el proveedor elegido para P3. Al inicio del trabajo, ejecutar una prueba de acceso independiente con un proyecto autorizado por el equipo y un modelo Gemini configurado con salida estructurada. La prueba precede la implementación de P3. Inyectar `GEMINI_API_KEY` únicamente en el proceso servidor mediante su configuración de secretos. Mantener la clave fuera del frontend, las peticiones del navegador, Git, capturas y logs. [Configuración de claves](https://ai.google.dev/gemini-api/docs/api-key) · [Salidas estructuradas](https://ai.google.dev/gemini-api/docs/structured-output).

Para el desarrollo local, completar `GEMINI_API_KEY` y `GEMINI_MODEL` en el
`.env` de la raíz junto con las variables obligatorias de PostgreSQL. Desde la
raíz, ejecutar el sondeo en el contenedor de la API.

```powershell
docker compose run --rm --no-deps --build api python scripts/verificar_gemini.py
```

Para conservar el diagnóstico HTTP en la raíz al retirar el contenedor,
montar solo el archivo de log. Cada error agrega un registro JSON con los
encabezados de respuesta y el cuerpo después de enmascarar secretos. El log
queda ignorado por Git.

```powershell
$diagnostico = Join-Path (Get-Location) 'gemini-t001.local.log'
git check-ignore -v -- gemini-t001.local.log
if (-not (Test-Path -LiteralPath $diagnostico)) {
    New-Item -ItemType File -Path $diagnostico | Out-Null
}
docker compose run --rm --no-deps --build -v "${diagnostico}:/app/gemini-t001.local.log" api python scripts/verificar_gemini.py
```

1. Desde el servidor, solicitar una inferencia real con la vista minimizada y sintética de B y el fragmento de política sintética. Repetir con el glosario sintético. El adaptador puede probarse con los dos contextos preparados antes de conectar el índice RAG.
2. Verificar que se recibe una respuesta real en cada caso y que se puede validar contra el esquema interno. Cotejar recomendación o abstención con el control de publicación. Registrar solo hora, identificador de correlación, modelo efectivo, duración y resultado validado. Verificar que el navegador y los logs carecen de la clave.
3. Con el secreto ausente, el servidor debe informar indisponibilidad del proveedor sin exponer configuración en la respuesta. Un fallo de red, credenciales o cuota queda como fallo técnico. Documentar el resultado y confirmar con el equipo el proyecto y el modelo que se usarán en la demo.

### Resultado de T001 · 2026-12-07

Estado abierto. El sondeo `python backend/scripts/verificar_gemini.py` devolvió
el código 2 porque el proceso servidor carece de `GEMINI_API_KEY`. Tampoco se
encontró un `GEMINI_MODEL` configurado. Se verificó localmente el manejo de la
clave ausente y la validación de salidas de recomendación y abstención con datos
controlados. Se ejecutaron cero inferencias reales y todavía no hay un modelo
efectivo ni resultados del proveedor que registrar.

### Reintento de T001 por Compose · 2026-12-08

Se ejecutó el comando de esta guía con la configuración del `.env` privado.
La primera ejecución y el reintento devolvieron código de salida `1`.

| Caso sintético | Resultado en ambos intentos |
| --- | --- |
| Política con pauta aplicable | `HTTP 503`. No se recibió una recomendación que permitiera verificar la cita. |
| Glosario sin pauta aplicable | `HTTP 503`. No se recibió una abstención por respaldo insuficiente. |

El sondeo no obtuvo un modelo efectivo. T001 sigue abierta. La evidencia
del sondeo conserva solo los casos y sus códigos de error.

### Verificación de T001 con gemini-3.5-flash-lite · 2026-12-08

Se repitió el sondeo por Compose con `GEMINI_MODEL=gemini-3.5-flash-lite` y la
clave inyectada únicamente en el contenedor `api`. El proceso finalizó con
código de salida `0` y validó ambos casos sintéticos contra el esquema
estructurado:

| Fecha y hora UTC | Caso sintético | Modelo efectivo | Estado validado | Duración |
| --- | --- | --- | --- | --- |
| `2026-12-08T19:01:03.287469+00:00` | Política (`POL-SIM-01`) | `gemini-3.5-flash-lite` | `RECOMENDADA` | `1245 ms` |
| `2026-12-08T19:01:07.927614+00:00` | Glosario (`GLO-SIM-01`) | `gemini-3.5-flash-lite` | `ABSTENCION` | `4640 ms` |

El resultado confirma tanto la recomendación con cita literal válida como la
abstención por respaldo insuficiente, manteniendo `GEMINI_API_KEY` fuera de Git,
logs y navegador. T001 queda verificada y habilita T024.

## Evidencia de P3 · 2026-12-08

Se implementaron y verificaron T023–T026 (migraciones `008_corpus` y
`009_recomendaciones`, recuperación RAG por organización y versión de corpus,
adaptador servidor para Gemini con salida estructurada, validación de pertenencia,
literalidad y aplicabilidad, revalidación transaccional contra cierre concurrente,
rutas HTTP y sección P3 en `Hallazgos.tsx`).

- **Suite de backend**: **59/59** pruebas aprobadas (incluyendo los 6 contratos de
  `test_recomendaciones.py`, las 3 pruebas de corpus/citas de `test_recomendacion_p3.py`
  y las 5 pruebas de componentes RAG/Gemini/trazas en `test_componentes_p3.py`).
- **Compilación de frontend**: `vite build` exitoso (`3.63s`).
- **Ensayo en vivo (RAG real + `gemini-3.5-flash-lite`)** sobre la auditoría
  `473d433b12a8437ca5a4fd3fa3b770c7` y hallazgo B `0abefc40-293e-4dae-9a09-d9faba008b1f`:
  - `CORPUS-SIM@1` → `201`, `RECOMENDADA`, acción `VERIFICAR_AUTORIZACION_PUBLICIDAD` con
    cita literal de `POL-SIM-01@1#publicidad`.
  - `CORPUS-SIM@2` → `201`, `ABSTENCION`, `SOPORTE_INSUFICIENTE`, `afirmaciones: []`.
  - Trazas P3 registradas en orden: `RAG_RESULTADO`, `GENAI_RESULTADO (RECOMENDADA)`,
    `RAG_RESULTADO`, `GENAI_RESULTADO (ABSTENCION)` y observación del agente
    `ABSTENCION_EVIDENCIA_INSUFICIENTE`.

## Evidencia de la prueba E2E integrada (T029) · 2026-12-08

Se ejecutó `backend/tests/e2e/test_demo_integrada.py` contra PostgreSQL 16,
servidor MCP real por stdio, recuperación RAG real y `gemini-3.5-flash-lite`
desde el contenedor `api` (`1 test in 21.366s · OK`):

1. **P1**: Un solo ID de auditoría completó `COMPLETADA_PARCIAL` con A
   (`SIN_HALLAZGO`), B (`POSIBLE_INCONSISTENCIA`, `riesgoPreliminar: MEDIO`) y C
   (`INDETERMINADO`), con la observación `COBERTURA_PARCIAL` del agente apuntando
   al mismo ID de cobertura incompleta de C.
2. **B abierto (`EN_REVISION`)**: Se registró revisión inicial manteniendo B
   abierto durante P2 y P3.
3. **P2**: Exportación y reproducción con `coincide: true` para A/B/C y **cero
   llamadas** a fuentes, MCP, subprocesos, RAG, Gemini o red; traza P2 con
   `MOTOR_EJECUTADO (OK)`.
4. **P3 real**: `CORPUS-SIM@1` devolvió `201 RECOMENDADA` con acción
   `VERIFICAR_AUTORIZACION_PUBLICIDAD` y cita literal de `POL-SIM-01@1#publicidad`;
   `CORPUS-SIM@2` devolvió `201 ABSTENCION` (`SOPORTE_INSUFICIENTE`,
   `afirmaciones: []`); se verificaron los cinco eventos de traza P3.
5. **Cierre final**: Se cerró B (`201 CERRADO`), un intento posterior devolvió
   `409 HALLAZGO_CERRADO` con cero invocaciones RAG/Gemini, y se conservaron
   ambas salidas previas y la evaluación original de B.

## Evidencia de reproducibilidad desde clon limpio (T035) · 2026-12-08

- **Revisión candidata clonada**: `7c825f09aad23dd2251c20c5b43089256cf18de4` (rama `entregable-2-aj`).
- **Entorno**: clon temporal aislado (`huelladata-t035`) con volumen PostgreSQL nuevo, `.env` creado desde `.env.example` e ignorado por Git (`git check-ignore -q .env` → OK).
- **Resultados verificados**:
  - `docker compose config --quiet` y `docker compose up --build -d --wait` → 4 servicios saludables y migraciones `001`–`010` aplicadas.
  - Salud de API → `{"status":"ok","database":"ok"}`; frontend → HTTP `200`.
  - Aislamiento de secretos → contenedor `frontend` sin `GEMINI_API_KEY` ni `PGPASSWORD` (`CLEAN`); clave entregada solo a `api`.
  - Validación documental → `python tools/check_specs.py` OK y `tests/` `6/6 OK` (`0.361s`).
  - Frontend → `npm run build` exitoso (`4.93s`).
  - Demo integrada **T029** con Gemini real (`gemini-3.5-flash-lite`) → `1 test in 8.349s · OK`.
  - Enlaces a evidencia de skills comprobados: [`skills/evidencia/verificar-trazabilidad.md`](../../skills/evidencia/verificar-trazabilidad.md) y [`skills/evidencia/analizar-cobertura-auditoria.md`](../../skills/evidencia/analizar-cobertura-auditoria.md).

## Controles complementarios

1. En ejecuciones separadas, detener el worker después de confirmar la solicitud, durante lecturas paginadas, después de sellar el snapshot y después de confirmar resultados antes del acuse. Reiniciar con la misma base. Comprobar que cada trabajo confirmado conserva su ID, que usa la última generación y que se materializa un solo resultado por evento/regla y un solo hallazgo correspondiente. Medir recuperación y alcance de fallos por separado.
2. En ensayos del contrato HTTP, solicitar P3 en `PENDIENTE` y en `EN_REVISION` y comprobar `201`. Cerrar un hallazgo de prueba mientras RAG o GenAI está en curso y verificar `409 HALLAZGO_CERRADO` sin persistir la salida en curso.
3. Ejecutar 20 intentos cruzados y 10 intentos de escritura a través del servidor MCP de la demo. Confirmar las denegaciones y revisar que las trazas queden libres de identificadores crudos y secretos. Probar con reloj controlado la expiración y la limpieza según los plazos que apruebe el equipo.

Registrar versión, casos ejecutados y resultados. Mantener separados los objetivos de RNF de las mediciones, y dejar F-06 pendiente de la consulta con especialista.
