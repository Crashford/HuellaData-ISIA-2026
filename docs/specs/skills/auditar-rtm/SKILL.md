---
name: auditar-rtm
description: Auditar y proponer correcciones de trazabilidad.
---
# Flujo
Leer SDD, reglas, dominio, features y RTM. Ejecutar `python tools/check_specs.py`. Detectar requisitos sin fila/escenario, etiquetas huérfanas, duplicados y referencias inexistentes. Comparar semánticamente criterios con escenarios (el checker solo revisa estructura); no dar por aprobado el producto. Proponer actualización de filas CSV basada en IDs existentes, no crear escenarios ficticios. Aplicar solo con aprobación; ejecutar `python -m unittest discover -s tests -v` y conservar salida. Reportar errores antes/después y riesgos no cubiertos. No marcar IMPLEMENTADO ni PROBADO sin evidencia.
