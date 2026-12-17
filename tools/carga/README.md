# Ensayos de carga de la API · RNF-01 y RNF-03

Los objetivos se toman de los [requisitos de la Entrega 1](../../docs/specs/requisitos.md) y sus [escenarios Gherkin](../../docs/specs/features/no-funcionales.feature). Se mide por separado la latencia a 20 RPS y la capacidad a 22 RPS. Cada corrida tiene 600 s de llegadas y su propio proyecto, red y volumen PostgreSQL.

El [ensayo RNF-02](RNF-02.md) mide la finalización del worker en una corrida independiente.

## Perfil

| Peso | Ruta | Respuesta que cuenta como éxito |
|---:|---|---|
| 40 % | `GET /auditorias/{id}` | `200`, ID de la auditoría de partida y colección `evaluaciones`. |
| 40 % | `GET /auditorias/{id}/trazas?etapa=P1&limite=20` | `200` y colección `eventos`. |
| 20 % | `POST /auditorias` | `202`, ID nuevo y `Location` que apunta a ese ID. Un ID ya observado invalida el éxito. |

Se usa [auditoria_abc.json](../../backend/tests/fixtures/auditoria_abc.json) en `ORG-SIM`, con un auditor sintético y migraciones limpias. El generador crea una auditoría inicial con la solicitud del fixture y espera `COMPLETADA_PARCIAL` y trazas P1. La preparación se excluye de la ventana. Las dos lecturas consultan esa misma auditoría ya procesada. El encolado usa el mismo cuerpo sintético y una clave `Idempotency-Key` con el UUID de la corrida y el número de llegada. El token vive en memoria y se guarda como digest solo en el PostgreSQL de la corrida. Los resultados contienen metadatos de solicitudes e IDs sintéticos.

Un reloj monotónico programa la secuencia estado, trazas, encolado, estado y trazas a intervalos de 50 ms o aproximadamente 45,45 ms. El generador lanza una tarea HTTP por llegada sin esperar la respuesta de la anterior. Usa HTTP/1.1 persistente, hasta 128 solicitudes en vuelo y un plazo cliente total de 2 s. Si falta capacidad o el planificador pierde un intervalo, registra la llegada sin enviarla. El cliente no reintenta las solicitudes del perfil. Una llamada cuenta como enviada cuando HTTPX registra que ha terminado de escribir la solicitud en el transporte, sin presuponer que el servidor la aceptó. La evidencia permite distinguir retrasos del planificador, llegadas sin cupo, errores antes de completar el envío y envíos tardíos. La tasa efectiva divide las solicitudes enviadas durante la ventana por 600 s.

A 22 llegadas/s y con el plazo de 2 s, 44 solicitudes simultáneas representan dos segundos completos de llegadas. El cupo de 128 deja margen para ese nivel. Las pruebas del instrumento comprueban por separado que respuestas simuladas de 300 ms permiten seguir programando llegadas y que un cupo agotado queda reflejado como solicitudes sin enviar.

## Cálculo y veredicto

- **RNF-01** — Se incluyen las respuestas HTTP con cuerpo completo para solicitudes enviadas durante los 600 s, incluso si la respuesta se completó durante el drenaje. Se incluyen todos los códigos HTTP observados en esa población. La latencia cliente va desde el inicio de la tarea HTTP hasta la lectura completa del cuerpo e incluye conexión o espera de conexión si ocurre. Ordenar las latencias ascendentemente y usar el elemento en posición `ceil(p*N/100)` para P95 y P99, con posiciones desde uno. Los timeouts y errores sin cuerpo completo se informan aparte.
- **RNF-03** — Los éxitos por segundo cuentan los éxitos de la tabla con envío y respuesta completa dentro de la ventana, divididos por 600. Los éxitos en el drenaje se informan aparte. La proporción de 5xx usa como denominador las solicitudes enviadas durante la ventana de las que se observó un código HTTP, incluidas las respuestas recibidas durante el drenaje. Un 5xx observado sigue en el numerador si luego falla la lectura del cuerpo. Los errores sin código y los timeouts se informan por separado.
- **Integridad del perfil** — El resumen indica si se registró y envió en la ventana la totalidad de las llegadas previstas (12 000 para RNF-01 y 13 200 para RNF-03). Si hay desviación, el resultado de los umbrales medidos se presenta junto a la tasa real como evidencia parcial del perfil nominal. Un ensayo abreviado `--segundos` sirve para verificar el instrumento.

## Reproducción en PowerShell

Ejecutar desde la raíz con Docker Desktop y Compose. El overlay limita API y PostgreSQL a 1,5 CPU y 3 GiB cada uno, y cada réplica del worker a 0,5 CPU y 1 GiB. En total son 4 CPU y 8 GiB de límites para el sistema bajo prueba. Los límites se aplican por contenedor dentro de una VM Docker compartida. El generador corre en otro contenedor, con 1,5 CPU y 3 GiB adicionales, en la red del proyecto. Compose conserva las pausas de reintento del worker de 15 y 30 s. Gemini se deshabilita en el overlay. Usar un puerto local libre y directorios de salida nuevos para conservar la evidencia previa.

```powershell
$env:HUELLADATA_DB_NAME = 'huelladata_carga'
$env:HUELLADATA_DB_USER = 'huelladata_carga'
$env:HUELLADATA_DB_PASSWORD = 'solo-carga-sintetica'
foreach ($funcion in 'MIGRACIONES', 'API', 'WORKER') {
  Set-Item "Env:HUELLADATA_DB_${funcion}_USER" -Value "carga_$($funcion.ToLowerInvariant())"
  Set-Item "Env:HUELLADATA_DB_${funcion}_PASSWORD" -Value ([guid]::NewGuid().ToString("N"))
}
$env:HUELLADATA_API_PORT = '18931'
$env:HUELLADATA_REINTENTOS_SEGUNDOS = '15,30'
$env:GEMINI_API_KEY = ''
$env:GEMINI_MODEL = ''
$repo = (Get-Location).Path

foreach ($n in '01', '03') {
  $proyecto = "huelladata-e3-rnf$n"
  $salida = Join-Path $repo "reports/carga/repeticion-rnf-$n"
  New-Item -ItemType Directory -Path $salida -ErrorAction Stop | Out-Null
  docker compose -f compose.yaml -f tools/carga/compose.yaml -p $proyecto `
    up --build -d --wait api worker
  if ($LASTEXITCODE -ne 0) { throw "Falló el arranque de $proyecto" }
  docker compose -f compose.yaml -f tools/carga/compose.yaml -p $proyecto `
    run --rm --no-deps -T --name "$proyecto-generador" -e PYTHONDONTWRITEBYTECODE=1 `
    -v "${repo}/tools/carga/ensayo_api.py:/ensayo/ensayo_api.py:ro" `
    -v "${repo}/backend/tests/fixtures/auditoria_abc.json:/ensayo/auditoria_abc.json:ro" `
    -v "${salida}:/resultados" migraciones sh -c `
    "pip install --no-cache-dir -q httpx==0.28.1 && python /ensayo/ensayo_api.py RNF-$n /resultados"
  $codigo = $LASTEXITCODE
  docker compose -f compose.yaml -f tools/carga/compose.yaml -p $proyecto `
    exec -T postgres psql -U huelladata_carga -d huelladata_carga `
    -c 'SELECT estado, count(*) FROM auditorias GROUP BY estado ORDER BY estado'
  docker compose -f compose.yaml -f tools/carga/compose.yaml -p $proyecto down --volumes
  if ($codigo -ne 0) { throw "Falló el generador de $proyecto con salida $codigo" }
}
```

Las corridas originales guardaron por separado la revisión Git, los SHA-256 del fixture y generador, las versiones de Docker/Compose/PostgreSQL/FastAPI/Uvicorn/psycopg, los IDs de imagen y los límites efectivos obtenidos con `docker inspect`. El conteo final de auditorías por estado da contexto a la carga de los workers. Mide estado de la cola tras la ventana y queda fuera de los criterios de latencia API y capacidad.

## Auditar una corrida guardada

`muestras.jsonl.gz` tiene un registro por llegada en orden de finalización, con número, ruta lógica, tiempo previsto, retraso de planificación, envío y finalización cuando aplican, código, latencia y clasificación de éxito o error. `resumen.json` contiene los metadatos y los agregados. Los campos terminados en `_ms` son milisegundos relativos al inicio o duraciones según el nombre.

El código de salida del generador indica si se pudo ejecutar la captura. El resultado del umbral y la integridad del perfil se consultan en `resumen.json`, lo que permite conservar un ensayo con métricas fuera del objetivo.

Con Python 3.11 o posterior y `httpx==0.28.1` instalado, recalcular sin levantar Compose:

```powershell
python tools/carga/ensayo_api.py RNF-01 reports/carga/rnf-01 --recalcular
python tools/carga/ensayo_api.py RNF-03 reports/carga/rnf-03 --recalcular
python -m unittest discover -s tools/carga -p test_ensayo_api.py -v
```

Consultar el [reporte medido](../../reports/carga/reporte.md) y los archivos `entorno.txt` de cada corrida para conocer las condiciones observadas.
