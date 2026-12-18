# RNF-02 · Tiempo desde la aceptación hasta estado terminal

La [línea base](../../docs/specs/requisitos.md) y el [escenario RNF-02](../../docs/specs/features/no-funcionales.feature) fijan 30 auditorías de 100 eventos y hasta 20 documentos de dos páginas por auditoría, con dos workers. Los umbrales son P95 ≤ 90 s y P99 ≤ 180 s.

## Flujo bajo prueba

- [El agente P1](../../backend/src/auditoria/agente.py#L41) recibe los eventos por MCP y consulta el historial por titular. [El servidor MCP](../../backend/src/integraciones/servidor_mcp.py#L72) lee un fixture JSON y filtra registros ya formados. [RegistroDocumental](../../backend/src/integraciones/modelo.py#L32) admite tipo, finalidad, vigencia y referencia de evidencia. [El evaluador de snapshots](../../backend/src/auditoria/evaluacion_snapshot.py#L50) valida esos campos y construye autorizaciones y revocaciones.
- Con el perfil `estructurado` (predeterminado), esa ruta procesa los historiales ya estructurados del fixture. No extrae campos de páginas ni invoca Gemini, y el resultado es evidencia parcial de RNF-02. El perfil `documental`, al final de esta guía, incluye la extracción. Los 20 registros estructurados sustituyen la carga documental disponible en el prototipo. Contabilizar 0 documentos y 0 páginas procesadas.
- El fixture se genera de manera determinista para `ORG-SIM`, con 100 eventos entre las 08:00 y 09:39 UTC del 1 de noviembre de 2026, repartidos en los tres titulares reconocidos por P1. Las finalidades alternan facturación y publicidad. Los 20 registros de autorización de facturación se reparten 7/7/6 entre los mismos titulares. El fixture no inyecta fallos. Se usa una base nueva migrada por Compose, sin auditorías previas, y la misma entrada por cada trabajo. Cada POST a `/auditorias` tiene una clave de idempotencia propia.
- La cadencia prevista es un POST por segundo durante 30 llegadas, con plazo HTTP de 5 s. El cliente envía secuencialmente, sin esperar la finalización de auditorías. Si un POST tarda más que el intervalo, el siguiente sale al quedar libre el cliente y su retraso queda en `envio_real_s`. El script identifica si el `202`, su cuerpo, `Location` y el ID persistido concuerdan. Una aceptación persistida se puede recuperar por clave idempotente aunque falte la confirmación HTTP.

## Marcas y cálculo

La aceptación se toma de `outbox_auditoria.ocurrido_en` del evento `AuditoriaSolicitada`, escrito en [la misma transacción que la auditoría y su trabajo](../../backend/src/auditoria/trabajos.py#L66) antes de devolver `202`. El fin se toma de `auditorias.terminada_en`, asignado por [el worker al persistir un estado terminal](../../backend/src/auditoria/agente.py#L81). Ambas marcas las genera PostgreSQL con `clock_timestamp()`. Se resta fin menos aceptación para el mismo ID. Las marcas anteceden la confirmación de sus transacciones, por lo que la duración corresponde al intervalo registrado por el sistema y no mide el tiempo de propagación de la respuesta HTTP.

Tras el último POST se sondea PostgreSQL en lotes con una pausa de 0,5 s entre consultas, hasta observar los 30 estados terminales o alcanzar 240 s desde ese POST. Un terminal puede hacerse visible entre consultas. La demora de detección es aproximadamente el intervalo de sondeo más el tiempo de consulta. No se añade a las duraciones, que se calculan con las marcas persistidas. El sondeo empieza después del envío, por lo que un trabajo que termine durante ese bloque se detecta en la primera consulta. Los casos posteriores al plazo conservan su tiempo si se observan, pero quedan fuera de los percentiles. Las no aceptadas, `FALLIDA`, `COMPLETADA_PARCIAL` y las aceptadas sin terminal en plazo quedan identificadas. En los percentiles entran todos los terminales en plazo con ambas marcas, incluidos los fallidos. El rango es `ceil(p*N/100)` con posiciones desde uno. Para `N=30`, P95 ocupa el puesto 29 y P99 el puesto 30, que es el máximo.

Por cada auditoría se cotejan los IDs de eventos del fixture contra los capturados, los del snapshot y los evaluados. Se cotejan los IDs de registros documentales capturados contra el snapshot y el fixture, y se verifica que sus referencias aparezcan en el conjunto de evidencias de las evaluaciones. Los volúmenes y resultados quedan en [la evidencia medida](../../reports/carga/rnf-02/reporte.md).

## Reproducción en PowerShell

Ejecutar desde la raíz. El overlay empleado en RNF-01/RNF-03 aporta cuotas agregadas de 4 CPU y 8 GiB para API, PostgreSQL y dos workers, y desactiva Gemini. El overlay adicional sustituye el fixture bajo el punto de montaje del worker. Los límites se aplican por contenedor en una VM compartida. Use un destino nuevo para preservar la corrida anterior.

```powershell
$repo = (Get-Location).Path
$salida = Join-Path $repo 'reports/carga/repeticion-rnf-02'
New-Item -ItemType Directory -Path $salida -ErrorAction Stop | Out-Null
$env:HUELLADATA_RNF02_FIXTURE = Join-Path $salida 'fixture.json'
python tools/carga/ensayo_auditoria.py --generar-fixture $env:HUELLADATA_RNF02_FIXTURE
if ($LASTEXITCODE -ne 0) { throw 'No se generó el fixture' }

$env:HUELLADATA_DB_NAME = 'huelladata_rnf02'
$env:HUELLADATA_DB_USER = 'huelladata_rnf02'
$env:HUELLADATA_DB_PASSWORD = 'solo-carga-sintetica'
foreach ($funcion in 'MIGRACIONES', 'API', 'WORKER') {
  Set-Item "Env:HUELLADATA_DB_${funcion}_USER" -Value "carga_$($funcion.ToLowerInvariant())"
  Set-Item "Env:HUELLADATA_DB_${funcion}_PASSWORD" -Value ([guid]::NewGuid().ToString("N"))
}
$env:HUELLADATA_API_PORT = '18932'
$env:HUELLADATA_REINTENTOS_SEGUNDOS = '15,30'
$env:GEMINI_API_KEY = ''
$env:GEMINI_MODEL = ''
$proyecto = 'huelladata-e3-rnf02'
$compose = @('-f','compose.yaml','-f','tools/carga/compose.yaml',
             '-f','tools/carga/compose.rnf02.yaml','-p',$proyecto)

docker compose @compose up --build -d --wait api worker
if ($LASTEXITCODE -ne 0) { throw 'Falló el arranque de Compose' }
try {
  docker compose @compose run --rm --no-deps -T -e PYTHONDONTWRITEBYTECODE=1 `
    -v "${repo}/tools/carga/ensayo_auditoria.py:/ensayo/ensayo_auditoria.py:ro" `
    -v "${salida}:/resultados" migraciones python /ensayo/ensayo_auditoria.py `
    --salida /resultados --fixture /resultados/fixture.json
  if ($LASTEXITCODE -ne 0) { throw 'Falló el instrumento' }
  foreach ($replica in 1,2) { docker logs "$proyecto-worker-$replica" }
} finally {
  docker compose @compose down --volumes
}

python tools/carga/ensayo_auditoria.py --recalcular (Join-Path $salida 'muestras.jsonl')
```

La generación del fixture y el recálculo usan la biblioteca estándar de Python. La medición usa `psycopg` dentro de la imagen del backend. La salida del instrumento indica si la captura se ejecutó. `resumen.json` conserva el resultado de los umbrales y el estado de la aceptación formal.

## Perfil documental (RF-02 incluido)

El perfil `documental` es el que corresponde al escenario completo. Las 20 autorizaciones de cada auditoría llegan como documentos sintéticos de **dos páginas** en texto libre, unos 1 600 caracteres por página, con la vigencia escrita en español ("desde el 1 de octubre de 2026 hasta el 1 de diciembre de 2026"). El worker los lee con `leer_documento` y extrae finalidad y vigencia con Gemini. La validación local exige citas literales y descarta el texto. Para las 30 auditorías son 600 documentos y 1 200 páginas, y cada documento es una llamada a Gemini.

Requisitos:
- `GEMINI_EXTRACCION_API_KEY` y `GEMINI_EXTRACCION_MODEL` (por ejemplo `gemini-3.5-flash-lite`). Es la credencial del worker. La clave de P3 (`GEMINI_API_KEY`) sigue vacía en el ensayo.
- Una cuota de proveedor suficiente para unas 600 solicitudes en pocos minutos. Con dos workers y `HUELLADATA_EXTRACCION_CONCURRENCIA=4` hay hasta 8 llamadas simultáneas. Los `429` se reintentan dos veces (2 s y 5 s). Si persisten, el documento queda `ERROR` y el ensayo no cumple.

El bloque es el de la sección anterior, con estos cambios:

```powershell
$salida = Join-Path $repo 'reports/carga/rnf-02-documental'
python tools/carga/ensayo_auditoria.py --generar-fixture $env:HUELLADATA_RNF02_FIXTURE --perfil documental
$env:GEMINI_EXTRACCION_API_KEY = '<clave del worker>'   # o cárgala desde .env
$env:GEMINI_EXTRACCION_MODEL = 'gemini-3.5-flash-lite'
$env:HUELLADATA_EXTRACCION_CONCURRENCIA = '4'
$proyecto = 'huelladata-e3-rnf02-doc'
# ... mismo arranque de Compose ...
#   ... migraciones python /ensayo/ensayo_auditoria.py --salida /resultados --fixture /resultados/fixture.json --perfil documental
```

`resumen.json` añade `documentos_procesados`, `paginas_procesadas`, `extracciones_por_estado`, `extracciones_correctas` (el registro extraído coincide con la vigencia que expresa el texto) y `auditorias_con_texto_documental_en_snapshot`, que debe ser 0. `aceptacion_formal` vale `CUMPLE_PERFIL_DOCUMENTAL` solo si las 30 auditorías terminan `COMPLETADA` en plazo, se procesan los 600 documentos sin `ERROR` y P95 ≤ 90 s y P99 ≤ 180 s. En cualquier otro caso vale `NO_CUMPLE_PERFIL_DOCUMENTAL`.
