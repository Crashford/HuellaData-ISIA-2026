param(
    [string]$Proyecto = 'huelladata-e3-sd10',
    [int]$PuertoApi = 18109,
    [int]$PuertoFrontend = 15184
)

$ErrorActionPreference = 'Stop'
if ($Proyecto -notmatch '^huelladata-e3-sd10(?:-[a-z0-9-]+)?$') {
    throw 'Usa un nombre de proyecto exclusivo del ensayo SD-10.'
}

function Confirmar-Docker([string]$Paso) {
    if ($LASTEXITCODE -ne 0) { throw "$Paso terminó con código $LASTEXITCODE." }
}

$filtro = "label=com.docker.compose.project=$Proyecto"
$contenedores = docker ps -aq --filter $filtro
Confirmar-Docker 'Inspección de contenedores'
$volumenes = docker volume ls -q --filter $filtro
Confirmar-Docker 'Inspección de volúmenes'
$redes = docker network ls -q --filter $filtro
Confirmar-Docker 'Inspección de redes'
if ($contenedores -or $volumenes -or $redes) { throw 'El proyecto debe ser nuevo.' }

$variables = @{
    HUELLADATA_DB_NAME = 'huelladata_sd10'
    HUELLADATA_DB_USER = 'huelladata_sd10'
    HUELLADATA_DB_PASSWORD = 'local-sd10-password'
    HUELLADATA_DB_MIGRACIONES_USER = 'sd10_migrador'
    HUELLADATA_DB_MIGRACIONES_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_API_USER = 'sd10_api'
    HUELLADATA_DB_API_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_DB_WORKER_USER = 'sd10_worker'
    HUELLADATA_DB_WORKER_PASSWORD = [guid]::NewGuid().ToString('N')
    HUELLADATA_API_PORT = "$PuertoApi"
    HUELLADATA_FRONTEND_PORT = "$PuertoFrontend"
    GEMINI_API_KEY = 'marcador-ficticio-sd14'
    GEMINI_MODEL = 'gemini-sintetico'
}
$anteriores = @{}
foreach ($nombre in $variables.Keys) {
    $anteriores[$nombre] = [Environment]::GetEnvironmentVariable($nombre, 'Process')
    [Environment]::SetEnvironmentVariable($nombre, $variables[$nombre], 'Process')
}

$envFile = New-TemporaryFile
$opciones = @('--env-file', $envFile.FullName, '-p', $Proyecto)
try {
    docker compose @opciones up -d --build --wait postgres api worker frontend
    Confirmar-Docker 'Arranque Compose'
    docker compose @opciones exec -T postgres postgres --version
    Confirmar-Docker 'Versión PostgreSQL'
    docker compose @opciones exec -T api python -c 'import os,sys; marcador=os.getenv("GEMINI_API_KEY") == "marcador-ficticio-sd14"; print("API tiene el marcador:", marcador); sys.exit(not marcador)'
    Confirmar-Docker 'SD-14 API'
    docker compose @opciones exec -T worker python -c 'import os,sys; existe="GEMINI_API_KEY" in os.environ; print("Worker tiene la variable:", existe); sys.exit(existe)'
    Confirmar-Docker 'SD-14 worker'

    @'
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
const archivos = readdirSync("dist", {recursive: true, withFileTypes: true}).filter(f => f.isFile());
const env = Object.hasOwn(process.env, "GEMINI_API_KEY");
const bundle = archivos.some(f => {
    const contenido = readFileSync(join(f.parentPath, f.name));
    return contenido.includes("marcador-ficticio-sd14") || contenido.includes("GEMINI_API_KEY");
});
console.log({env, bundle, archivos: archivos.length});
process.exit(env || bundle || archivos.length === 0 ? 1 : 0);
'@ | docker compose @opciones exec -T frontend sh -c 'node --version && npm run build && node --input-type=module'
    Confirmar-Docker 'SD-14 frontend'

    docker compose @opciones run --rm --no-deps -e GEMINI_API_KEY= -e GEMINI_MODEL= -e PYTHONDONTWRITEBYTECODE=1 -v "${PWD}/backend/tests:/app/tests:ro" migraciones sh -c 'python --version && pip install --no-cache-dir -q httpx && python -m unittest discover -s tests -v'
    Confirmar-Docker 'Suite de backend'
}
finally {
    try {
        docker compose @opciones down --volumes
        Confirmar-Docker 'Limpieza del proyecto de ensayo'
    }
    finally {
        Remove-Item -LiteralPath $envFile.FullName
        foreach ($nombre in $variables.Keys) {
            [Environment]::SetEnvironmentVariable($nombre, $anteriores[$nombre], 'Process')
        }
    }
}
