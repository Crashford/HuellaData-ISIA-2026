# HuellaData — Auditor inteligente de tratamiento de datos personales
Proyecto ISIA 2026-II · Grupo 6 · Entrega 2 en desarrollo

HuellaData audita retrospectivamente operaciones de tratamiento de datos personales. Contrasta evidencia de sistemas empresariales con las autorizaciones aplicables y presenta hallazgos explicables para revisión humana. El prototipo local usa fuentes y políticas sintéticas.

## Estado y punto de reanudación

| Incremento | Estado |
| --- | --- |
| P1 · Auditoría | Verificado desde la aplicación. El agente del servidor consulta las fuentes por MCP, evalúa los casos sintéticos A/B/C y permite revisar el hallazgo de B. |
| P2 · Reproducción | Verificado con la auditoría de P1, el snapshot y las reglas versionadas. Reproduce los estados y sus referencias sin llamadas a las fuentes ni a Gemini. Pendiente de aprobación del equipo según el último registro. |
| P3 · RAG y Gemini | Implementación pendiente. Están preparadas las pruebas de contrato y el corpus sintético propuesto para revisión. T001 obtuvo una recomendación con cita válida y sigue abierta hasta verificar la abstención. |

Para retomar, consulta el estado y las dependencias en [tasks.md](specs/001-prototipo-auditoria/tasks.md). Confirma con el equipo la aprobación de P2 y del corpus de T022 antes de empezar T023. Usa la [especificación](specs/001-prototipo-auditoria/spec.md), el [plan](specs/001-prototipo-auditoria/plan.md) y los contratos [HTTP](specs/001-prototipo-auditoria/contracts/api.md) y [MCP y eventos](specs/001-prototipo-auditoria/contracts/events.md) para implementar y verificar cada tarea. Con Spec Kit en Codex, indica a `$speckit-implement` el rango de tareas que se ha acordado ejecutar.

## Requisitos de desarrollo

- **Git** para clonar la rama `entregable-2`.
- **Docker y Docker Compose** con el motor en ejecución. Docker Desktop incluye Compose. Los contenedores proporcionan Python 3.12 para FastAPI y el worker, Node.js 22 para React y PostgreSQL 16. [Instalación de Docker Compose](https://docs.docker.com/compose/install/)
- **Conexión a internet** para descargar las imágenes base y las dependencias durante la primera compilación.
- **Python 3.11 o posterior** si vas a ejecutar las pruebas documentales o de backend directamente desde tu equipo.
- **Una clave de Gemini y un modelo con salida estructurada** para ejecutar T001 y las pruebas de inferencia real de P3. El arranque y los recorridos P1 y P2 funcionan con esas variables vacías.

Comprueba que tu terminal puede usar Git, Compose y el motor de Docker:

```powershell
git --version
docker compose version
docker info
```

## Instalación y ejecución local

### 1. Clonar y preparar la configuración

Para un clon nuevo, ejecuta en PowerShell:

```powershell
git clone --branch entregable-2 https://github.com/Crashford/HuellaData-ISIA-2026.git
Set-Location HuellaData-ISIA-2026
Copy-Item -LiteralPath .env.example -Destination .env
```

En Bash, usa `cd HuellaData-ISIA-2026` y `cp .env.example .env` para los dos últimos pasos. Si ya tienes un `.env`, edítalo directamente para conservar tus valores.

| Variable en `.env` | Qué configurar |
| --- | --- |
| `HUELLADATA_DB_NAME` y `HUELLADATA_DB_USER` | Obligatorios. Para una base local nueva, puedes usar `huelladata` en ambos. |
| `HUELLADATA_DB_PASSWORD` | Obligatoria. Elige una contraseña local propia. |
| `HUELLADATA_API_PORT` y `HUELLADATA_FRONTEND_PORT` | La plantilla usa `18000` y `5173`. Cámbialos si ya están ocupados. |
| `GEMINI_API_KEY` y `GEMINI_MODEL` | Complétalos para hacer inferencias reales. Usa el ID de API del modelo. |

PostgreSQL inicializa un volumen nuevo con las tres variables de base. La API, el worker y las migraciones usan esos mismos valores. Con un volumen existente, usa los valores con los que se inicializó o actualiza las credenciales en PostgreSQL antes de cambiar la configuración.

Ejecuta Compose desde la raíz. Las variables exportadas en la terminal tienen prioridad sobre `.env`. Usa comillas simples en `.env` para valores con un signo `$` literal.

`.env` es la fuente privada para el desarrollo local y Git lo ignora. Guarda allí las claves, tokens, usuarios y contraseñas, y las URLs privadas completas, incluidas las que contienen credenciales. Agrega a `.env.example` el nombre de cada variable nueva, con un valor vacío si es privada. Declárala en Compose únicamente para el servicio que la consume. El frontend solo recibe la dirección del proxy interno de la API.

### 2. Compilar, ejecutar y comprobar

Valida la configuración y levanta los servicios desde la raíz:

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Compose prepara la base y ejecuta las migraciones antes de arrancar la API y el worker. Con los puertos de la plantilla, abre el [frontend local](http://localhost:5173/) y comprueba que la [salud de la API](http://localhost:18000/health) devuelve `{"status":"ok","database":"ok"}`.

Si un servicio falla al iniciar, consulta `docker compose ps -a` y `docker compose logs --tail 80 postgres migraciones api worker frontend`. Para finalizar la sesión, `docker compose stop` detiene los servicios y conserva el volumen de PostgreSQL.

### Probar P1 y P2

Genera una sesión sintética de auditor desde el contenedor y pega el token en el formulario de acceso local:

```powershell
@'
from datetime import UTC, datetime, timedelta
from src.seguridad import Sesion, crear_sesion
print(crear_sesion(Sesion("auditor-demo-p1", "ORG-SIM", "AUDITOR"), datetime.now(UTC) + timedelta(minutes=10)))
'@ | docker compose exec -T api python -
```

Solicita una auditoría con el intervalo que viene seleccionado y espera `COMPLETADA_PARCIAL`. A debe quedar `SIN_HALLAZGO`, B `POSIBLE_INCONSISTENCIA` y C `INDETERMINADO`. Desde la traza, abre la observación de cobertura parcial y coteja su referencia con la evaluación de C. Para P2, exporta el paquete JSON y reprodúcelo desde la misma auditoría. Si vas a usar B para P3, déjalo abierto hasta finalizar la revisión de la recomendación. [Guía de validación y evidencia](specs/001-prototipo-auditoria/quickstart.md)

### Probar Gemini

Completa `GEMINI_API_KEY` y `GEMINI_MODEL` en `.env` y ejecuta el sondeo de T001. La clave es opcional para arrancar y probar P1 y P2.

```powershell
docker compose run --rm --no-deps --build api python scripts/verificar_gemini.py
```

El sondeo verifica una recomendación con cita y una abstención por respaldo insuficiente. Si falla, la guía explica cómo conservar el diagnóstico HTTP local sin exponer credenciales. [Sondeo y diagnóstico de Gemini](specs/001-prototipo-auditoria/quickstart.md#prueba-temprana-de-inferencia-con-gemini)

## Pruebas y cambios

Desde la raíz, verifica las especificaciones y la compilación del frontend:

```powershell
python tools/check_specs.py
python -m unittest discover -s tests -v
docker compose exec -T frontend npm run build
```

Para la suite de backend, usa un entorno Python con `pip install -e '.[test]'` desde `backend/` y configura las variables `PG*` para una instancia PostgreSQL de prueba accesible desde ese entorno. Desde `backend/`, ejecuta `python -m unittest discover -s tests -v`. Las pruebas de integración preparan esquemas aislados. Las pruebas nuevas de P3 detectan la ausencia del endpoint hasta que se implemente. [Pruebas de backend](specs/001-prototipo-auditoria/quickstart.md#ensayo-funcional-de-recuperación-t016)

Al cerrar un bloque, registra en la [bitácora](docs/specs/bitacora-decisiones.md) las decisiones y la revisión del equipo. Añade a la guía la evidencia reproducible, marca en `tasks.md` las verificaciones que pasaron y conserva commits por bloque revisado.

## Mapa del repositorio

- [`backend/src/`](backend/src/) contiene la API FastAPI, el worker, el agente, el cliente y el servidor MCP, el motor de reglas y la revisión de hallazgos. Las [migraciones](backend/migrations/) definen el esquema PostgreSQL y las [pruebas](backend/tests/) verifican los contratos y recorridos.
- [`frontend/`](frontend/) contiene la interfaz React y el proxy local hacia la API.
- [Spec Kit](.specify/memory/constitution.md) contiene la constitución. Los [artefactos del prototipo](specs/001-prototipo-auditoria/) reúnen las tareas, decisiones técnicas y pruebas de aceptación.
- [`docs/specs/`](docs/specs/) reúne la línea base del dominio: [problema](docs/specs/problema.md), [DDD](docs/specs/dominio.md), [reglas](docs/specs/reglas.md), [requisitos](docs/specs/requisitos.md), [BDD](docs/specs/features/), [RTM](docs/specs/rtm.csv), [arquitectura](docs/specs/arquitectura.md), [diagramas](docs/specs/diagramas/), [skills](docs/specs/skills/), [hallazgos](docs/specs/hallazgos.md) y [SDLC](docs/specs/plan-sdlc.md).
