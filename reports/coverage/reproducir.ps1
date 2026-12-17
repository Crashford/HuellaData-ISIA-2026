param(
    [string]$Proyecto = 'huelladata-e3-cobertura',
    [string]$Salida = 'reports/coverage/medicion-local',
    [int]$PuertoApi = 18126,
    [int]$PuertoFrontend = 15186
)

$ErrorActionPreference = 'Stop'
function Confirmar([string]$Paso) {
    if ($LASTEXITCODE -ne 0) { throw "$Paso terminó con código $LASTEXITCODE." }
}

$filtro = "label=com.docker.compose.project=$Proyecto"
$contenedores = docker ps -aq --filter $filtro
Confirmar 'Consulta de contenedores'
$volumenes = docker volume ls -q --filter $filtro
Confirmar 'Consulta de volúmenes'
$redes = docker network ls -q --filter $filtro
Confirmar 'Consulta de redes'
if ($contenedores -or $volumenes -or $redes) { throw 'El proyecto Compose ya existe.' }
if (Test-Path -LiteralPath $Salida) { throw 'El directorio de salida ya existe.' }
$destino = (New-Item -ItemType Directory -Path $Salida).FullName

$revision = git rev-parse HEAD
Confirmar 'Revisión de partida'
$rama = git branch --show-current
Confirmar 'Rama'
$cambios = git status --porcelain=v1 --untracked-files=all -- compose.yaml backend/Dockerfile backend/.dockerignore backend/pyproject.toml backend/migrations backend/src backend/tests reports/coverage/coverage.ini reports/coverage/medir.py reports/coverage/reproducir.ps1
Confirmar 'Cambios en los insumos'
$insumos = git ls-files --cached --others --exclude-standard -- compose.yaml backend/Dockerfile backend/.dockerignore backend/pyproject.toml backend/migrations backend/src backend/tests backend/scripts reports/coverage/coverage.ini reports/coverage/medir.py reports/coverage/reproducir.ps1
Confirmar 'Inventario de insumos'
$huellas = foreach ($archivo in $insumos | Sort-Object -Unique) {
    if (Test-Path -LiteralPath $archivo -PathType Leaf) {
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivo).Hash.ToLowerInvariant()
        "$hash  $archivo"
    }
}
@("Rama $rama", "HEAD $revision", '', 'Cambios locales en insumos:', $cambios, '', 'SHA-256 de los insumos:') + $huellas |
    Set-Content -LiteralPath (Join-Path $destino 'revision.txt') -Encoding utf8NoBOM

$variables = @{
    HUELLADATA_DB_NAME = 'cobertura'
    HUELLADATA_DB_USER = 'cobertura_inicial'
    HUELLADATA_DB_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_MIGRACIONES_USER = 'cobertura_migrador'
    HUELLADATA_DB_MIGRACIONES_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_API_USER = 'cobertura_api'
    HUELLADATA_DB_API_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_WORKER_USER = 'cobertura_worker'
    HUELLADATA_DB_WORKER_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_API_PORT = "$PuertoApi"
    HUELLADATA_FRONTEND_PORT = "$PuertoFrontend"
    GEMINI_API_KEY = ''
    GEMINI_MODEL = ''
}
$anteriores = @{}
foreach ($nombre in $variables.Keys) {
    $anteriores[$nombre] = [Environment]::GetEnvironmentVariable($nombre, 'Process')
    [Environment]::SetEnvironmentVariable($nombre, $variables[$nombre], 'Process')
}
$envFile = New-TemporaryFile
$opciones = @('--env-file', $envFile.FullName, '-p', $Proyecto)
try {
    docker compose @opciones config --quiet
    Confirmar 'Validación de Compose'
    docker compose @opciones up --build -d --wait --wait-timeout 120
    Confirmar 'Arranque de Compose'

    $docker = docker version --format '{{.Server.Version}}'
    Confirmar 'Versión de Docker'
    $compose = docker compose version --short
    Confirmar 'Versión de Compose'
    $postgres = docker compose @opciones exec -T postgres postgres --version
    Confirmar 'Versión de PostgreSQL'
    $servicios = docker compose @opciones ps --all --format '{{.Service}} {{.State}} {{.Health}} {{.ExitCode}}'
    Confirmar 'Estado de los servicios'
    $api = Invoke-WebRequest -TimeoutSec 10 -Uri "http://127.0.0.1:$PuertoApi/health"
    $frontend = Invoke-WebRequest -TimeoutSec 10 -Uri "http://127.0.0.1:$PuertoFrontend/"
    $proxy = Invoke-WebRequest -TimeoutSec 10 -Uri "http://127.0.0.1:$PuertoFrontend/api/health"
    if ($api.StatusCode -ne 200 -or ($api.Content | ConvertFrom-Json).database -ne 'ok' -or
        $frontend.StatusCode -ne 200 -or $proxy.StatusCode -ne 200 -or
        ($proxy.Content | ConvertFrom-Json).database -ne 'ok') { throw 'Falló la comprobación HTTP del arranque.' }
    @(
        "Proyecto $Proyecto con PostgreSQL y volumen nuevos.",
        'docker compose up --build -d --wait --wait-timeout 120: salida 0.',
        "Docker $docker; Compose $compose; $postgres.",
        $servicios,
        "API /health: $($api.StatusCode) $($api.Content)",
        "Frontend /: $($frontend.StatusCode)",
        "Frontend /api/health: $($proxy.StatusCode) $($proxy.Content)"
    ) | Set-Content -LiteralPath (Join-Path $destino 'arranque.txt') -Encoding utf8NoBOM

    docker compose @opciones run --rm --no-deps -T -e GEMINI_API_KEY= -e GEMINI_MODEL= -e PYTHONDONTWRITEBYTECODE=1 -v "${PWD}/backend/tests:/app/tests:ro" -v "${PWD}/reports/coverage:/instrumento:ro" -v "${destino}:/evidencia" migraciones sh -c 'python -m pip install --no-cache-dir -q coverage==7.18.0 httpx==0.28.1 && python /instrumento/medir.py'
    Confirmar 'Suite instrumentada'
}
finally {
    try {
        docker compose @opciones down --volumes
        Confirmar 'Retiro del proyecto de medición'
    }
    finally {
        Remove-Item -LiteralPath $envFile.FullName
        foreach ($nombre in $variables.Keys) {
            [Environment]::SetEnvironmentVariable($nombre, $anteriores[$nombre], 'Process')
        }
    }
}
