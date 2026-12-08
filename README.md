# HuellaData — Auditor inteligente de tratamiento de datos personales
Proyecto ISIA 2026-II · Grupo 6 · Entrega 2 completada

HuellaData audita retrospectivamente operaciones de tratamiento de datos personales. Contrasta evidencia de sistemas empresariales con las autorizaciones aplicables y presenta hallazgos explicables para revisión humana. El prototipo local usa fuentes y políticas sintéticas.

## Estado del prototipo

| Incremento | Estado |
| --- | --- |
| P1 · Auditoría | Verificado y aprobado. El agente del servidor consulta las fuentes por MCP (stdio), evalúa A/B/C y permite revisar y cerrar hallazgos. |
| P2 · Reproducción | Verificado y aprobado. Exporta y reproduce el snapshot sellado de A/B/C con versiones congeladas y cero llamadas externas. |
| P3 · RAG y Gemini | Verificado. Recuperación RAG versionada (`CORPUS-SIM@1` / `CORPUS-SIM@2`), adaptador Gemini en servidor (`gemini-3.5-flash-lite`), validación de citas/aplicabilidad, concurrencia contra cierre y vista en `Hallazgos.tsx`. |
| Fase 6 · Validación | Verificados T027 (retención física 30/90/90/365 días), T028 (20 accesos cruzados, 10 escrituras MCP denegadas y trazas sin secretos), T029 (prueba E2E integrada) y skills en `skills/`. |

Consulta el detalle de tareas en [tasks.md](specs/001-prototipo-auditoria/tasks.md), la [especificación](specs/001-prototipo-auditoria/spec.md), el [plan](specs/001-prototipo-auditoria/plan.md), los contratos [HTTP](specs/001-prototipo-auditoria/contracts/api.md) y [MCP y eventos](specs/001-prototipo-auditoria/contracts/events.md), y la [bitácora](docs/specs/bitacora-decisiones.md).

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
| `GEMINI_API_KEY` y `GEMINI_MODEL` | Complétalos para hacer inferencias reales en P3 y T001 (modelo verificado: `gemini-3.5-flash-lite`). |

PostgreSQL inicializa un volumen nuevo con las tres variables de base. La API, el worker y las migraciones usan esos mismos valores. Con un volumen existente, usa los valores con los que se inicializó o actualiza las credenciales en PostgreSQL antes de cambiar la configuración.

Ejecuta Compose desde la raíz. Las variables exportadas en la terminal tienen prioridad sobre `.env`. Usa comillas simples en `.env` para valores con un signo `$` literal.

`.env` es la fuente privada para el desarrollo local y Git lo ignora. Guarda allí las claves, tokens, usuarios y contraseñas, y las URLs privadas completas, incluidas las que contienen credenciales. Agrega a `.env.example` el nombre de cada variable nueva, con un valor vacío si es privada. Declárala en Compose únicamente para el servicio que la consume. El frontend solo recibe la dirección del proxy interno de la API.

### 2. Compilar, ejecutar y comprobar

El arranque completo está definido en [`compose.yaml`](compose.yaml) (estándar Docker Compose v2) usando las variables de `.env` (creado desde [`.env.example`](.env.example)). Valida la configuración y levanta los servicios desde la raíz:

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

### Probar P3 (RAG y Gemini) en la aplicación

Con `GEMINI_API_KEY` y `GEMINI_MODEL` configurados en `.env` y el hallazgo B aún abierto (`PENDIENTE` o `EN_REVISION`):

1. En **Hallazgos y revisión humana**, selecciona `CORPUS-SIM@1 · Política aplicable` y pulsa **Solicitar recomendación**. Debe devolver `RECOMENDADA` con la acción `VERIFICAR_AUTORIZACION_PUBLICIDAD` y una cita literal de `POL-SIM-01@1#publicidad`.
2. Selecciona `CORPUS-SIM@2 · Glosario sin pauta` y vuelve a solicitar. Debe devolver `ABSTENCION` con motivo `SOPORTE_INSUFICIENTE` y sin acciones recomendadas.
3. Revisa en **Traza de ejecución** los eventos P3 (`RAG_RESULTADO`, `GENAI_RESULTADO` y `ABSTENCION_EVIDENCIA_INSUFICIENTE`).
4. Finalmente cierra B con motivo y evidencia; comprueba que el historial y las recomendaciones previas se conservan.

### Probar Gemini (sondeo aislado T001)

Completa `GEMINI_API_KEY` y `GEMINI_MODEL` en `.env` y ejecuta el sondeo de T001. La clave es opcional para arrancar y probar P1 y P2.

```powershell
docker compose run --rm --no-deps --build api python scripts/verificar_gemini.py
```

El sondeo verifica una recomendación con cita y una abstención por respaldo insuficiente. Si falla, la guía explica cómo conservar el diagnóstico HTTP local sin exponer credenciales. [Sondeo y diagnóstico de Gemini](specs/001-prototipo-auditoria/quickstart.md#prueba-temprana-de-inferencia-con-gemini)

## Pruebas y verificación

### 1. Validación documental (sin contenedores ni proveedor externo)

```powershell
python tools/check_specs.py
python -m unittest discover -s tests -v
```

### 2. Pruebas de backend sin proveedor externo y compilación de frontend

Las pruebas de integración crean esquemas PostgreSQL aislados. Al ejecutarse sin `GEMINI_API_KEY`, la prueba E2E con proveedor real (`tests/e2e/test_demo_integrada.py`) se omite automáticamente y el resto de la suite (P1, P2, contratos/citas P3, retención T027 y aislamiento T028) corre sin red externa:

```powershell
docker compose run --rm -e GEMINI_API_KEY= -v "${PWD}/backend/tests:/app/tests:ro" api sh -c "pip install --no-cache-dir -q httpx && python -m unittest discover -s tests -v"
docker compose exec -T frontend npm run build
```

### 3. Pruebas que requieren Gemini en el servidor

Con `GEMINI_API_KEY` y `GEMINI_MODEL` configurados únicamente en `.env` (ej. `gemini-3.5-flash-lite`):

```powershell
docker compose run --rm --no-deps api python scripts/verificar_gemini.py
docker compose run --rm -v "${PWD}/backend/tests:/app/tests:ro" api sh -c "pip install --no-cache-dir -q httpx && PYTHONPATH=/app/tests python -m unittest -v tests/e2e/test_demo_integrada.py"
```

Al cerrar un bloque, registra en la [bitácora](docs/specs/bitacora-decisiones.md) las decisiones y la revisión del equipo. Añade a la guía la evidencia reproducible, marca en `tasks.md` las verificaciones que pasaron y conserva commits por bloque revisado.

## Mapa del repositorio

- [`backend/src/`](backend/src/) contiene la API FastAPI, el worker, el agente, el cliente y el servidor MCP, el motor de reglas, recuperación RAG, adaptador Gemini, retención física y revisión de hallazgos. Las [migraciones](backend/migrations/) (`001`–`010`) definen el esquema PostgreSQL y las [pruebas](backend/tests/) verifican contratos, integración y E2E.
- [`frontend/`](frontend/) contiene la interfaz React (P1, P2 y P3) y el proxy local hacia la API.
- [`skills/`](skills/) contiene las skills propias de [verificación de trazabilidad](skills/verificar-trazabilidad/SKILL.md) y [análisis de cobertura](skills/analizar-cobertura-auditoria/SKILL.md) junto con su [evidencia fechada](skills/evidencia/).
- [Spec Kit](.specify/memory/constitution.md) contiene la constitución. Los [artefactos del prototipo](specs/001-prototipo-auditoria/) reúnen las tareas, decisiones técnicas y pruebas de aceptación.
- [`docs/specs/`](docs/specs/) reúne la línea base del dominio: [problema](docs/specs/problema.md), [DDD](docs/specs/dominio.md), [reglas](docs/specs/reglas.md), [requisitos](docs/specs/requisitos.md), [BDD](docs/specs/features/), [RTM](docs/specs/rtm.csv), [arquitectura](docs/specs/arquitectura.md), [diagramas](docs/specs/diagramas/), [skills](docs/specs/skills/), [hallazgos](docs/specs/hallazgos.md) y [SDLC](docs/specs/plan-sdlc.md).
