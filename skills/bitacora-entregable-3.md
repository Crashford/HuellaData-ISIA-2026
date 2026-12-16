# Bitácora del Entregable 3 · HuellaData

**Estado** — Revisión estática de Master realizada con IA para el Paso 2. Pendiente de confirmación por un integrante del equipo. Las ejecuciones automatizadas anotadas aquí corresponden al asistente.

## Plantilla para pruebas, evals, seguridad y Skills

- **Fecha y paso** — Fecha local y nombre de la actividad.
- **Objetivo y requisitos** — Resultado esperado, IDs y criterios de aceptación aplicables.
- **Archivos o artefactos** — Rutas, revisión de partida y nombres de casos o mediciones.
- **Comandos y entorno** — Invocaciones reproducibles, configuración y dependencias de la ejecución.
- **Resultados observados** — Aprobados, fallidos, omitidos o métricas con su alcance.
- **Decisiones y motivo** — Qué se decidió y qué evidencia respalda la decisión.
- **Revisión humana y pendientes** — Para cada hallazgo real, conservar el artefacto generado por IA, la evidencia del problema, la corrección, la nueva verificación y quién lo revisó, si ya ocurrió.
- **Uso en el informe** — Sección que puede citar la evidencia.

## Paso 1 · Diagnóstico de la línea base

- **Fecha** — 2026-12-15, Bogotá.
- **Objetivo y requisitos** — Cotejar los 19 escenarios de la Entrega 1 con los casos automatizados y establecer una línea base de ejecución y cobertura para el Entregable 3.
- **Archivos y artefactos** — Rama `entregable-3`, commit `13d592781950a6b56f029b8c52c6b6cc5a95b34a`. [Requisitos](../docs/specs/requisitos.md), [escenarios](../docs/specs/features/), [RTM](../docs/specs/rtm.csv), [especificación y contratos](../specs/001-prototipo-auditoria/), [README](../README.md), [pruebas documentales](../tests/) y [pruebas de backend](../backend/tests/). El diagnóstico se entregó en la respuesta del paso 1 y dejó el árbol versionado intacto.
- **Comandos y entorno** — `python tools/check_specs.py`, `python tools/check_specs.py --impacto RN-01` y `python -m unittest discover -s tests -v` desde la raíz. Para backend se usó `docker compose -p huelladata-e3-diag run --rm --build -e GEMINI_API_KEY= -e GEMINI_MODEL= -e PYTHONDONTWRITEBYTECODE=1 -v "${PWD}/backend/tests:/app/tests:ro" api sh -c "pip install --no-cache-dir -q httpx && python -m unittest discover -s tests -v"`, con PostgreSQL 16 aislado, valores locales temporales para `HUELLADATA_DB_*` y Python 3.12. La medición de código repitió la suite con `python -m coverage run -m unittest discover -s tests`, `python -m coverage combine` y `python -m coverage report --precision=2`. Se usó Coverage.py 7.18.0 con `source = src`, `branch = True`, `patch = subprocess, _exit` y `sigterm = True`.
- **Resultados observados en el diagnóstico** — Validación estructural de 19 requisitos, 10 reglas, 6 contextos y 19 filas de RTM. Pruebas documentales 6 aprobadas. Backend 64 casos, 63 aprobados, 0 fallidos y 1 omitido por Gemini (T029), en 83,371 s. La corrida instrumentada dio los mismos conteos. Gherkin tenía 6 escenarios cubiertos, 9 parciales y 4 sin cobertura según la revisión de aserciones. En todo `backend/src` se midió 91,59 % de sentencias (1 611/1 759), 76,36 % de ramas (336/440) y 88,54 % combinado (1 947/2 199), con el worker y los subprocesos MCP instrumentados. Estas cifras pertenecen al diagnóstico del commit de partida.
- **Decisiones y motivo** — Usar `backend/src` como alcance reproducible para incluir tanto las reglas como los módulos que las ejecutan. Registrar el 80 % por tipo de cobertura, porque la configuración versionada no fija una de esas métricas como criterio. Clasificar Gherkin por aserciones sobre el resultado esperado y proponer cerrar primero la aceptación determinista de P1.
- **Pendientes** — Medir RNF-01 (P95 ≤ 300 ms y P99 ≤ 600 ms a 20 RPS, 10 min, 80 % lectura/20 % encolado) y RNF-02 (P95 ≤ 90 000 ms y P99 ≤ 180 000 ms desde aceptación hasta estado terminal, 30 auditorías de 100 eventos y hasta 20 documentos de dos páginas, con dos workers). Quedaron pendientes capacidad, disponibilidad, recuperación operativa y la muestra de IA de la línea base. Las metas de latencia se consultaron en `docs/specs/requisitos.md` y `docs/specs/features/no-funcionales.feature`.
- **Uso en el informe** — Línea base, trazabilidad, cobertura y requisitos no funcionales.

## Paso 2 · Aceptación determinista de P1

- **Fecha** — 2026-12-15, Bogotá.
- **Objetivo y requisitos** — Completar las aserciones de RF-03, RF-04, RF-05, RF-06 y RF-10 contra [Gherkin](../docs/specs/features/funcionales.feature).
- **Archivos y artefactos** — Diff local sin commit en `backend/tests/` y esta bitácora. La utilidad [apoyo_p1.py](../backend/tests/apoyo_p1.py) permite suministrar al worker una copia temporal de las fuentes. Se reutilizó [auditoria_abc.json](../backend/tests/fixtures/auditoria_abc.json).

| ID | Caso y archivo | Brecha y comprobación observada |
|---|---|---|
| RF-03 | `test_crm_agota_reintentos_en_el_cursor_y_conserva_solo_la_pagina_confirmada` en [test_trabajos_p1.py](../backend/tests/test_trabajos_p1.py) | La evidencia anterior agotaba reintentos en la fuente documental. Ahora el agente confirma una primera página real del CRM, registra tres timeouts del mismo cursor y termina `COMPLETADA_PARCIAL`. Se comprueban cuatro lecturas en total, cobertura `PARCIAL`, trazas `COBERTURA_PARCIAL` y `REINTENTOS_AGOTADOS`, y exclusivamente `EV-SIM-001` en la cobertura y el snapshot. |
| RF-04 | `test_excepcion_sin_aprobar_y_sin_autorizacion_deja_evento_indeterminado` en [test_componentes_p1.py](../backend/tests/test_componentes_p1.py) | El caso anterior ejercitaba la excepción pendiente con autorización aplicable. El evento con identidad resuelta, cobertura completa, sin autorización y una sola excepción pendiente devuelve `INDETERMINADO` y `EXCEPCION_PENDIENTE`. |
| RF-05 | `test_a_b_c_y_referencia_de_cobertura_compartida_por_agente_y_motor` en [test_recorrido_p1.py](../backend/tests/integration/test_recorrido_p1.py) | La comprobación previa aceptaba referencias presentes sin cotejar su origen. B mantiene `POSIBLE_INCONSISTENCIA` y se comprueba el par exacto `SIM-CRM-002` y `SIM-AUT-002` obtenido del fixture independientemente de la respuesta. La comparación detecta referencias extra, repetidas o sustituidas. |
| RF-06 | `test_motor_detecta_inconsistencia_desde_la_revocacion_de_publicidad` en [test_componentes_p1.py](../backend/tests/test_componentes_p1.py) | La prueba previa llegaba al resolvedor temporal. El resolvedor y el motor se ejecutan ahora un microsegundo antes y exactamente a las 12:00 UTC con la misma autorización de publicidad, cobertura completa y sin excepción. Se observa el cambio de `SIN_HALLAZGO` a `POSIBLE_INCONSISTENCIA`, con la evidencia de revocación incorporada en el límite. |
| RF-10 | `test_cierre_de_b_requiere_auditor_motivo_y_evidencia` en [test_auditoria_p1.py](../backend/tests/contract/test_auditoria_p1.py) | La prueba conserva las comprobaciones del historial y vigila el transporte stdio de `ClienteMcp` durante el POST autorizado. Una llamada, incluso una que el servidor fuera a rechazar, dispara el guard y hace fallar la prueba. También compara bytes y fecha de modificación de la copia escribible que representa ambas fuentes. El cierre devuelve `201`, registra decisión, motivo, actor e instante UTC y deja cero envíos MCP y la copia sin cambios. |

### Comandos ejecutados desde la raíz

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python tools/check_specs.py
python -m unittest discover -s tests -v

$env:HUELLADATA_DB_NAME = 'huelladata_p1'
$env:HUELLADATA_DB_USER = 'huelladata_p1'
$env:HUELLADATA_DB_PASSWORD = 'solo-pruebas-locales'
$env:GEMINI_API_KEY = ''
$env:GEMINI_MODEL = ''
$casos = @(
  'test_trabajos_p1.TrabajosP1Tests.test_crm_agota_reintentos_en_el_cursor_y_conserva_solo_la_pagina_confirmada'
  'test_componentes_p1.PrecedenciaTests.test_excepcion_sin_aprobar_y_sin_autorizacion_deja_evento_indeterminado'
  'integration.test_recorrido_p1.RecorridoP1Tests.test_a_b_c_y_referencia_de_cobertura_compartida_por_agente_y_motor'
  'test_componentes_p1.PrecedenciaTests.test_motor_detecta_inconsistencia_desde_la_revocacion_de_publicidad'
  'contract.test_auditoria_p1.ContratoAuditoriaP1Tests.test_cierre_de_b_requiere_auditor_motivo_y_evidencia'
) -join ' '

docker compose -p huelladata-e3-p1 run --rm --build `
  -e GEMINI_API_KEY= -e GEMINI_MODEL= -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/app/tests `
  -v "${PWD}/backend/tests:/app/tests:ro" api sh -c `
  "pip install --no-cache-dir -q httpx && python -m unittest -v $casos"

docker compose -p huelladata-e3-p1 run --rm `
  -e GEMINI_API_KEY= -e GEMINI_MODEL= -e PYTHONDONTWRITEBYTECODE=1 `
  -v "${PWD}/backend/tests:/app/tests:ro" api sh -c `
  "pip install --no-cache-dir -q httpx && python -m unittest discover -s tests -v"

git diff --check
docker compose -p huelladata-e3-p1 down --volumes
```

- **Resultados observados** — Validación documental aprobada, con 6 casos unitarios aprobados. Ejecución dirigida con 5 aprobados, 0 fallidos y 0 omitidos en 5,427 s. Suite completa con 67 casos descubiertos, 66 aprobados, 0 fallidos y 1 omitido en 73,895 s. T029 se omitió por requerir Gemini real. Starlette emitió un aviso de deprecación de `httpx` en `TestClient` y ambas ejecuciones terminaron con salida 0.
- **Decisiones y motivo** — Usar `unittest` y el soporte PostgreSQL de la suite. En RF-03 el doble solicita una página de un evento al CRM real y simula `TIMEOUT` para la continuación. El agente, los reclamos, la persistencia y la captura quedan bajo prueba con pausas `(0, 0)` para comprobar el presupuesto sin esperar. En RF-06 se comprueba el código contractual `AUTORIZACION_NO_APLICABLE` y se identifica la revocación por el cambio en el límite y su referencia de evidencia. En RF-10, el control cubre la frontera MCP de la API y el archivo sintético usado en ese recorrido.
- **Revisión estática de Master con IA · 2026-12-15** — Se revisó `git diff -- backend/tests` contra los cinco criterios de Gherkin. RF-03 conserva la captura real, comprueba intentos y persistencia y coteja la secuencia exacta de IDs, con pausas cero. RF-04 verifica el motivo específico. RF-05 deriva las dos referencias del fixture y compara con multiplicidad. RF-06 compara estados y evidencias en el borde temporal. RF-10 observa los envíos MCP de la API y los cambios persistentes de la copia sintética. El control de RF-10 tiene ese alcance local, y RF-03 no mide tiempos de recuperación. La revisión estática no encontró un bloqueo para los cinco escenarios y no modificó las pruebas ni sus utilidades. La evidencia dinámica citada sigue siendo la del Paso 2.
- **Pendientes** — Confirmación humana de la revisión del diff por un integrante. El paso cubre la aceptación de estos cinco escenarios con fuentes sintéticas. La medición temporal de recuperación y la cobertura de código posterior a estos cambios quedan fuera de esta ejecución.
- **Uso en el informe** — Pruebas de aceptación, comprobación de reglas de negocio, evidencia de contrato y reproducibilidad.

## Paso 3 · Latencia y capacidad de la API

- **Fecha** — 2026-12-15, Bogotá.
- **Objetivo y requisitos** — Medir [RNF-01 y RNF-03](../docs/specs/features/no-funcionales.feature) en dos corridas independientes. RNF-01 pide P95 ≤ 300 ms y P99 ≤ 600 ms a 20 RPS, y RNF-03 pide ≥ 20 éxitos/s y ≤ 1 % de 5xx a 22 RPS. Ambos perfiles duran 600 s.
- **Archivos y artefactos** — [Generador](../tools/carga/ensayo_api.py), [controles del instrumento](../tools/carga/test_ensayo_api.py), [overlay de Compose](../tools/carga/compose.yaml), [reproducción y fórmulas](../tools/carga/README.md) y evidencia en `reports/carga/`.
- **Comandos y entorno** — `python tools/check_specs.py` y `python -m unittest discover -s tests -v` desde la raíz. Las corridas usan `docker compose -f compose.yaml -f tools/carga/compose.yaml -p huelladata-e3-rnf01 up --build -d --wait api worker` y su equivalente `huelladata-e3-rnf03`, un contenedor `run --rm --no-deps -T` para `python /ensayo/ensayo_api.py RNF-01 /resultados` o `RNF-03`, y `down --volumes` por proyecto. El [procedimiento](../tools/carga/README.md) incluye los montajes, la versión de HTTPX y las variables de entorno. Los controles del instrumento se ejecutaron con `python -m unittest discover -s /ensayo -p test_ensayo_api.py -v` dentro de la imagen de backend, montando `tools/carga` en `/ensayo`.
- **Decisiones y motivo** — Distribuir las lecturas entre estado (40 %) y trazas P1 (40 %) de una auditoría inicial ya procesada. El 20 % restante encola auditorías con claves únicas. Programar las llegadas con reloj monotónico, HTTP/1.1 persistente, hasta 128 en vuelo y timeout total de 2 s. La carga efectiva usa envíos durante la ventana, los percentiles incluyen cuerpos HTTP completos y el throughput exige respuestas exitosas dentro de la ventana. La mezcla, el drenaje y la separación de errores se documentan para poder recalcular las métricas.
- **Controles previos y del instrumento** — Pasaron las 6 pruebas documentales y los 3 controles del generador. El control de respuestas simuladas de 300 ms verifica que el planificador sigue ofreciendo llegadas y el control de cupo agotado comprueba su registro como llegadas sin enviar. Se conservó íntegro el diff de pruebas del Paso 2.
- **Resultados observados** — RNF-01 envió 12 000/12 000 solicitudes a 20 RPS, con 12 000 éxitos, P95 de 56,0857 ms, P99 de 79,2836 ms y cero timeouts o 5xx. RNF-03 envió 13 200/13 200 solicitudes a 22 RPS, con 13 160 éxitos dentro de la ventana (21,9333/s), cero 5xx y 40 timeouts sin código HTTP. No se perdieron llegadas previstas ni se enviaron tarde. Ambos umbrales se cumplieron para el perfil local. Se recalcularon independientemente los percentiles y conteos desde las muestras. El [reporte compacto](../reports/carga/reporte.md) enlaza los resúmenes, muestras, configuración efectiva y desglose por ruta. Se retiraron ambos proyectos y volúmenes de las corridas.
- **Limitaciones** — Los servicios suman límites de 4 CPU y 8 GiB con dos workers, PostgreSQL 16 y Gemini deshabilitado. El host de Docker comparte capacidad y las cuotas por contenedor no equivalen a un host dedicado. Las lecturas usan una sola auditoría sintética precalentada. Los resultados se interpretan para ese perfil local.
- **Pendientes** — Confirmación humana por un integrante. La causa de la ráfaga de timeouts de RNF-03 queda abierta. Sus registros se conservaron aun cuando el throughput y la tasa de 5xx cumplieron los umbrales.
- **Uso en el informe** — Ensayos de rendimiento, método de medición, resultados de aceptación local y límites de extrapolación.

## Revisión humana y hallazgos

El diagnóstico generado por IA en el paso 1 documentó las cinco brechas de aserción. La tabla del paso 2 vincula esa evidencia con las correcciones del diff local y la verificación dirigida. Durante esas ejecuciones no apareció un defecto de producto ni un hallazgo de seguridad nuevo que requiriera corregir la implementación. La revisión estática asistida por IA del Paso 2 no es una confirmación humana. Un integrante del equipo debe confirmarla.
