# Evidencia de uso · `verificar-trazabilidad`

- **Fecha**: `2026-12-08`
- **Skill ejecutada**: [`skills/verificar-trazabilidad/SKILL.md`](../verificar-trazabilidad/SKILL.md)
- **Entrada**: `RF-08` (Recomendación asistida con citas y abstención por soporte insuficiente)

## Validación estructural previa

- `python tools/check_specs.py` → `OK: 19 requisitos, 10 reglas, 6 contextos, 19 filas RTM. Cobertura estructural verificada.`
- `python -m unittest discover -s tests -v` → `Ran 6 tests · OK`

## Cadena verificada (`RF -> RN -> Gherkin -> Prueba del prototipo`)

| Eslabón | Referencia exacta | Resultado |
| --- | --- | --- |
| **Requisito** | `RF-08` en `docs/specs/rtm.csv` (fila 9: contextos `BC-04, BC-06`) y `docs/specs/requisitos.md` | Presente y vinculado a P3. |
| **Reglas de negocio** | `RN-06` (soporte/citas verificables y abstención) y `RN-09` (aislamiento y control de acceso) en `docs/specs/reglas.md` | Consistente con la fila RTM. |
| **Escenario Gherkin** | `@RF-08` · `Scenario: Sin fuente normativa` en `docs/specs/features/funcionales.feature` (líneas 45–49): *"Given una consulta sin fragmento normativo pertinente / When se genera recomendación / Then se indica soporte insuficiente sin cita inventada"*. | Cubierto de forma directa. |
| **Pruebas del prototipo** | - `backend/tests/integration/test_recomendacion_p3.py::AceptacionCitasP3Tests::test_glosario_literal_no_sustenta_una_accion` (`SOPORTE_INSUFICIENTE`, `afirmaciones: []`)<br>- `backend/tests/integration/test_recomendacion_p3.py::AceptacionCitasP3Tests::test_cita_ajena_al_corpus_o_extracto_alterado` (`CITAS_INVALIDAS`)<br>- `backend/tests/contract/test_recomendaciones.py::ContratoRecomendacionesTests::test_503_por_fallo_de_inferencia_sin_publicar_abstencion`<br>- `backend/tests/e2e/test_demo_integrada.py::DemoIntegradaE2ETests::test_recorrido_completo_un_solo_id_p1_p2_p3_y_cierre` (inferencia real con `CORPUS-SIM@1` y `CORPUS-SIM@2`) | Todas aprobadas en la suite de backend (`64` pruebas incluyendo E2E). |

## Conclusión

El vínculo `RF-08 -> RN-06/RN-09 -> @RF-08 -> pruebas P3/E2E` es completo y consistente tanto a nivel estructural (RTM) como funcional (pruebas controladas y prueba E2E con Gemini real).
