# HuellaData — Auditor inteligente de tratamiento de datos personales
Proyecto ISIA 2026-II | Entrega 1 | v0.1.0

## Equipo
Grupo 6   Yeison Forero           yaforeroro@unal.edu.co
          Alejandro Salazar        
          Jorge Celemin
          Pablo Olaya

## Propósito
Auditar retrospectivamente operaciones de tratamiento de datos en pymes colombianas, contrastando evidencia de ERP, CRM, POS y autorizaciones documentales. Generar hallazgos explicables, nunca sanciones ni decisiones jurídicas automáticas.

## Documentación
- [Problema y mercado](docs/specs/problema.md)
- [Dominio DDD](docs/specs/dominio.md)
- [Reglas](docs/specs/reglas.md)
- [SDD y NFR](docs/specs/requisitos.md)
- [BDD funcional](docs/specs/features/funcionales.feature) y [BDD no funcional](docs/specs/features/no-funcionales.feature)
- [RTM](docs/specs/rtm.csv), [arquitectura](docs/specs/arquitectura.md), [diagramas](docs/specs/diagramas/)
- [Bitácora](docs/specs/prompt-logbook.md), [Skills](docs/specs/skills/), [hallazgos](docs/specs/hallazgos.md), [SDLC](docs/specs/plan-sdlc.md)

## Validar especificaciones
Python 3.11+, sin dependencias externas:
```bash
python tools/check_specs.py
python tools/check_specs.py --impacto RN-01
python -m unittest discover -s tests -v
```
Los escenarios BDD son especificaciones; no hay implementación del producto ni pruebas de rendimiento ejecutadas. Los ejemplos son sintéticos. No incluir datos personales reales ni credenciales en Git.

Repositorio: https://github.com/Crashford/HuellaData-ISIA-2026

Pendiente: validación del equipo y especialista, investigación de equivalencia comercial, tag remoto y PDF oficial. La versión v0.1.0 identifica esta línea base documental, no un software operativo.
