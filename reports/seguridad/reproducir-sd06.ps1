param(
    [string]$Proyecto = 'huelladata-e3-sd06',
    [int]$PuertoBase = 18116,
    [string]$RevisionAnterior = 'bc71ea7bf86a9b5f7326b8412cd7ed5898e664d4'
)

$ErrorActionPreference = 'Stop'
if ($Proyecto -notmatch '^huelladata-e3-sd06(?:-[a-z0-9-]+)?$') {
    throw 'Usa un nombre de proyecto exclusivo de SD-06.'
}

function Confirmar([string]$Paso) {
    if ($LASTEXITCODE -ne 0) { throw "$Paso terminó con código $LASTEXITCODE." }
}

function Confirmar-ProyectoNuevo([string]$Nombre) {
    $filtro = "label=com.docker.compose.project=$Nombre"
    $contenedores = docker ps -aq --filter $filtro
    Confirmar 'Comprobación de contenedores'
    $volumenes = docker volume ls -q --filter $filtro
    Confirmar 'Comprobación de volúmenes'
    $redes = docker network ls -q --filter $filtro
    Confirmar 'Comprobación de redes'
    if ($contenedores -or $volumenes -or $redes) { throw "El proyecto $Nombre debe ser nuevo." }
}

function Probar-Recorrido {
    $token = docker compose @opciones run --rm -T --no-deps migraciones python /sd06.py sembrar
    Confirmar 'Preparación del corpus y la sesión'
    $token | docker compose @opciones exec -T api python /sd06.py recorrido
    Confirmar 'Recorrido P1–P3 y cierre'
}

function Probar-Identidades {
    $inicial = docker compose @opciones exec -T postgres psql -XAt -d $env:HUELLADATA_DB_NAME -U $env:HUELLADATA_DB_USER -c 'SELECT current_user'
    Confirmar 'Identidad de inicialización'
    if ($inicial -ne $env:HUELLADATA_DB_USER) { throw 'Identidad de inicialización inesperada.' }
    Write-Output "Inicialización: identidad $inicial."
    docker compose @opciones run --rm -T --no-deps migraciones python /sd06.py permisos migrador $env:HUELLADATA_DB_MIGRACIONES_USER
    Confirmar 'Permisos del migrador'
    docker compose @opciones exec -T api python /sd06.py permisos api $env:HUELLADATA_DB_API_USER
    Confirmar 'Permisos de la API'
    docker compose @opciones exec -T worker python /sd06.py permisos worker $env:HUELLADATA_DB_WORKER_USER
    Confirmar 'Permisos del worker'
}

$nuevo = "$Proyecto-nuevo"
$existente = "$Proyecto-existente"
Confirmar-ProyectoNuevo $nuevo
Confirmar-ProyectoNuevo $existente
$base = git show "${RevisionAnterior}:compose.yaml"
Confirmar 'Lectura de Compose anterior'
$raiz = (Get-Location).Path
$envFile = New-TemporaryFile
$baseFile = New-TemporaryFile
$overrideFile = New-TemporaryFile
$base | Set-Content -LiteralPath $baseFile.FullName -Encoding utf8NoBOM
@'
x-volumenes-sd06: &volumenes
  - ./reports/seguridad/verificar-sd06.py:/sd06.py:ro
  - ./backend/tests:/verificacion:ro
services:
  api:
    volumes: *volumenes
  migraciones:
    volumes: *volumenes
  worker:
    volumes: *volumenes
'@ | Set-Content -LiteralPath $overrideFile.FullName -Encoding utf8NoBOM

$valores = @{
    HUELLADATA_DB_NAME = 'sd06_app'
    HUELLADATA_DB_USER = 'sd06_inicial'
    HUELLADATA_DB_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_MIGRACIONES_USER = 'sd06_migrador'
    HUELLADATA_DB_MIGRACIONES_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_API_USER = 'sd06_api'
    HUELLADATA_DB_API_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_WORKER_USER = 'sd06_worker'
    HUELLADATA_DB_WORKER_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_API_PORT = "$PuertoBase"
    HUELLADATA_REINTENTOS_SEGUNDOS = '0,0'
    GEMINI_API_KEY = ''
    GEMINI_MODEL = ''
}
$anterior = @{}
foreach ($variable in $valores.Keys) {
    $anterior[$variable] = [Environment]::GetEnvironmentVariable($variable, 'Process')
    [Environment]::SetEnvironmentVariable($variable, $valores[$variable], 'Process')
}
$comunes = @('--project-directory', $raiz, '--env-file', $envFile.FullName)
$actual = @('-f', 'compose.yaml', '-f', $overrideFile.FullName)
$legado = @('-f', $baseFile.FullName, '-f', $overrideFile.FullName)
$opcionesNuevo = $comunes + $actual + @('-p', $nuevo)
$opcionesExistente = $comunes + $actual + @('-p', $existente)
$opcionesLegado = $comunes + $legado + @('-p', $existente)
try {
    $opciones = $opcionesNuevo
    Write-Output 'Volumen nuevo'
    docker compose @opciones up -d --build --wait --wait-timeout 120 api worker
    Confirmar 'Arranque con roles en volumen nuevo'
    Probar-Identidades
    Probar-Recorrido

    $env:HUELLADATA_API_PORT = "$($PuertoBase + 1)"
    $opciones = $opcionesLegado
    Write-Output 'Volumen existente con la configuración anterior'
    docker compose @opciones up -d --build --wait --wait-timeout 120 api worker
    Confirmar 'Arranque de Compose anterior'
    $migrador = docker compose @opciones run --rm -T --no-deps migraciones python /sd06.py identidad
    Confirmar 'Identidad anterior de migraciones'
    $api = docker compose @opciones exec -T api python /sd06.py identidad
    Confirmar 'Identidad anterior de la API'
    $worker = docker compose @opciones exec -T worker python /sd06.py identidad
    Confirmar 'Identidad anterior del worker'
    if ($migrador -ne $env:HUELLADATA_DB_USER -or $api -ne $migrador -or $worker -ne $migrador) {
        throw 'La configuración anterior no presentó el principal compartido esperado.'
    }
    Write-Output "Identidad anterior común: $api (inicialización, migraciones, API y worker)."
    Probar-Recorrido
    docker compose @opciones stop api worker
    Confirmar 'Detención de procesos anteriores'
    $antes = docker compose @opciones run --rm -T --no-deps migraciones python /sd06.py huella
    Confirmar 'Huella de filas y secuencia antes'

    $opciones = $opcionesExistente
    docker compose @opciones up -d --build --wait --wait-timeout 120 api worker
    Confirmar 'Cambio a roles separados conservando el volumen'
    $despues = docker compose @opciones run --rm -T --no-deps migraciones python /sd06.py huella
    Confirmar 'Huella de filas y secuencia después'
    if ($antes -ne $despues) { throw 'Las huellas antes y después difieren.' }
    Write-Output 'Tablas de la aplicación, historial de migraciones y secuencia: huellas antes/después iguales.'
    docker compose @opciones logs --no-log-prefix migraciones
    Confirmar 'Resultado de migraciones en volumen existente'
    Probar-Identidades
    Probar-Recorrido

    docker compose @opciones run --rm -T --no-deps -e PYTHONDONTWRITEBYTECODE=1 -v "${PWD}/backend/tests:/app/tests:ro" migraciones sh -c 'python --version && pip install --no-cache-dir -q httpx && python -m unittest discover -s tests -v'
    Confirmar 'Regresión backend con identidad del migrador'
}
finally {
    docker compose @opcionesNuevo down --volumes --remove-orphans
    $salidaNuevo = $LASTEXITCODE
    docker compose @opcionesExistente down --volumes --remove-orphans
    $salidaExistente = $LASTEXITCODE
    Remove-Item -LiteralPath $envFile.FullName, $baseFile.FullName, $overrideFile.FullName
    foreach ($variable in $valores.Keys) {
        [Environment]::SetEnvironmentVariable($variable, $anterior[$variable], 'Process')
    }
    if ($salidaNuevo -ne 0 -or $salidaExistente -ne 0) { throw 'Falló la limpieza de los proyectos de ensayo.' }
}
