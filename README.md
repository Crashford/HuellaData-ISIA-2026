# HuellaData — Auditor inteligente de tratamiento de datos personales
Proyecto ISIA 2026-II | Entrega 1 | v0.1.0

## Equipo
Grupo 6  

## Propósito
Auditar retrospectivamente operaciones de tratamiento de datos en pymes colombianas, contrastando evidencia de ERP, CRM, POS y autorizaciones documentales. Generar hallazgos explicables, nunca sanciones ni decisiones jurídicas automáticas.

## Documentación
- [Problema y mercado](docs/specs/problema.md)
- [Dominio DDD](docs/specs/dominio.md)
- [Reglas](docs/specs/reglas.md)
- [SDD y NFR](docs/specs/requisitos.md)
- [BDD funcional](docs/specs/features/funcionales.feature) y [BDD no funcional](docs/specs/features/no-funcionales.feature)
- [RTM](docs/specs/rtm.csv), [arquitectura](docs/specs/arquitectura.md), [diagramas](docs/specs/diagramas/)
- [Bitácora de decisiones](docs/specs/bitacora-decisiones.md), [Skills](docs/specs/skills/), [hallazgos](docs/specs/hallazgos.md), [SDLC](docs/specs/plan-sdlc.md)

## Arranque local con Docker Compose

Trabaja en la rama `entregable-2`. Desde la raíz del repositorio, copia la plantilla en PowerShell:

```powershell
Copy-Item .env.example .env
```

Configura `HUELLADATA_DB_NAME`, `HUELLADATA_DB_USER` y `HUELLADATA_DB_PASSWORD` en `.env`. PostgreSQL inicializa un volumen nuevo con esos valores, que también usan la API, el worker y las migraciones. Con un volumen existente, usa los valores con los que se inicializó o actualiza las credenciales en PostgreSQL antes de cambiar la configuración.

Ejecuta Compose desde la raíz. Las variables exportadas en la terminal tienen prioridad sobre `.env`. Usa comillas simples en `.env` para valores con un signo `$` literal.

`.env` es la fuente privada para el desarrollo local y Git lo ignora. Guarda allí las claves, tokens, usuarios y contraseñas, y las URLs privadas completas, incluidas las que contienen credenciales. Agrega a `.env.example` el nombre de cada variable nueva, con un valor vacío si es privada. Declárala en Compose únicamente para el servicio que la consume. El frontend solo recibe la dirección del proxy interno de la API.

Para comprobar el acceso a Gemini con dos casos sintéticos, completa `GEMINI_API_KEY` y `GEMINI_MODEL` en `.env`. Compose entrega esas variables al servicio `api`.

```powershell
docker compose run --rm --no-deps --build api python scripts/verificar_gemini.py
```

Para validar la configuración sin imprimir valores y levantar el entorno de desarrollo:

```powershell
docker compose config --quiet
docker compose up --build -d --wait
```

Con los puertos de la plantilla, abre el [frontend local](http://localhost:5173/) o consulta la [salud de la API](http://localhost:18000/health).

## Validar especificaciones
Python 3.11+, sin dependencias externas:
```bash
python tools/check_specs.py
python tools/check_specs.py --impacto RN-01
python -m unittest discover -s tests -v
```
Los escenarios BDD describen el comportamiento esperado. Los ejemplos son sintéticos. Mantén los datos personales reales y las credenciales fuera de Git.

Repositorio: https://github.com/Crashford/HuellaData-ISIA-2026

Pendiente: validación del equipo y especialista, investigación de equivalencia comercial, tag remoto y PDF oficial. La versión v0.1.0 identifica esta línea base documental, no un software operativo.
