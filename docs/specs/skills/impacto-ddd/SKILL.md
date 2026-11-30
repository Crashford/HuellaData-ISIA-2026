---
name: impacto-ddd
description: Propagar cambios de reglas hacia DDD, SDD, BDD y RTM.
---
# Flujo
Entrada: ID RN y cambio propuesto, evidencia, alcance. Leer reglas.md, dominio.md, requisitos.md, RTM y features. Ejecutar `python tools/check_specs.py --impacto RN-01` sustituyendo ID. Identificar dependencias directas y revisar context map para transitivas. Proponer diff de invariantes, requisitos, escenarios positivos y negativos, RTM y diagramas. No inventar normas ni aprobar excepciones. Solicitar aprobación humana antes de aplicar. Ejecutar checker y unittest después de cambios; reportar pruebas reales y pendientes.
Salida: regla, contextos, requisitos, archivos, impacto indirecto, riesgos, diffs y estado de aprobación. Si ID desconocido, detenerse y reportar error.
