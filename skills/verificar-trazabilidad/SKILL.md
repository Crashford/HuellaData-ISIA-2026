---
name: verificar-trazabilidad
description: Verifica la cadena de trazabilidad RF/RNF -> RN -> escenario Gherkin -> prueba automatizada del prototipo apoyándose en la RTM y tools/check_specs.py.
---

# Flujo de verificación de trazabilidad

1. Ejecutar `python tools/check_specs.py` y `python -m unittest discover -s tests -v` desde la raíz para validar la cobertura estructural de `docs/specs/rtm.csv`.
2. Recibir un identificador de requisito (`RF-xx` o `RNF-xx`) como entrada.
3. Localizar su fila en `docs/specs/rtm.csv` y extraer:
   - Contextos (`BC-xx`)
   - Reglas de negocio (`RN-xx`)
   - Archivo y etiqueta BDD (`docs/specs/features/*.feature`, `@RF-xx` / `@RNF-xx`)
4. Contrastar el enunciado del requisito (`docs/specs/requisitos.md`), las reglas (`docs/specs/reglas.md`) y el escenario Gherkin (`docs/specs/features/*.feature`) contra los casos de prueba reales en `backend/tests/`.
5. Verificar que exista al menos una prueba automatizada que cubra la conducta exigida por el escenario y reportar cualquier brecha o cobertura parcial pendiente.
6. Registrar fecha, entrada, resultado y referencias exactas en `skills/evidencia/verificar-trazabilidad.md` sin exponer secretos ni datos sensibles.
