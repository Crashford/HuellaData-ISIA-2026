# HD-019 · aprobado

- Revisión base `ae67774acb6a74f43df4fac5892518446cd7313e`
- Artefacto `hd-019-refactor.patch` · calibracion · SHA-256 `862e00a380ebfb2396b186ce7b001935fc773c67fc75335ef2c4c6adb127104f`

## Versiones

```text
{
  "python_anfitrion": "3.14.7",
  "sha256_instrumento": {
    "grader.py": "388141b0ba54e674f1b6a5631711da1a344b4f4af33599410628109dc76e901a",
    "verificadores/piloto.py": "67312c7a02056ee4e4929552d2e614ec7d02e75d03358df416584fdc42a56298",
    "verificadores/controles.py": "e69715354790909256214c08c53f797d8d981180016e3f74c4f3dee3ad455fdf",
    "golden_dataset.jsonl": "38844552b87418f0cdd3ad4f06e6bc67fdf9a487ea2390926a35246a484a9288"
  },
  "git": "git version 2.53.0.windows.3",
  "imagen": "sha256:84b03f1fc9458ba8000c5590a6fda338b7c521bde3e47a8acfe5460108ac4293",
  "docker": "29.8.1",
  "entorno": "Salida 0\n3.12.16\n{'fastapi': '0.168.1', 'psycopg': '3.3.10', 'pydantic': '2.14.4', 'starlette': '1.10.0', 'httpx': '0.28.1', 'ruff': '0.11.13'}"
}
```

## Controles

### alcance · aprobado

```text
Patch textual aplicable solo a backend/src/configuracion.py, backend/tests/test_persistencia.py
```

### compilacion · aprobado

```text
python -m compileall -q src tests
Salida 0

```

### lint · aprobado

```text
ruff check --isolated --no-cache --select E9,F63,F7,F82 src/configuracion.py tests/test_persistencia.py
Salida 0
All checks passed!
```

### arquitectura · aprobado

```text
python /grader/controles.py arquitectura
Salida 0
38 módulos Python inspeccionados; sin dependencias estáticas prohibidas
```

### unitarias · aprobado

```text
python -m unittest -v test_persistencia.RetencionTests
Salida 0
test_plazos_positivos_y_variable_invalida (test_persistencia.RetencionTests.test_plazos_positivos_y_variable_invalida) ... ok
test_plazos_sin_aprobar_quedan_pendientes_y_se_rechazan_invalidos (test_persistencia.RetencionTests.test_plazos_sin_aprobar_quedan_pendientes_y_se_rechazan_invalidos) ... ok
test_reloj_utc_y_plazos_independientes (test_persistencia.RetencionTests.test_reloj_utc_y_plazos_independientes) ... ok

----------------------------------------------------------------------
Ran 3 tests in 0.000s

OK
```

### esquemas_contratos · aprobado

```text
sh -ec cd /candidato && python tools/check_specs.py && python -m unittest discover -s tests -v && cd backend && python /grader/controles.py contratos HD-019
Salida 0
OK: 19 requisitos, 10 reglas, 6 contextos, 19 filas RTM. Cobertura estructural verificada.
OpenAPI conserva POST/202 y GET/200 de auditoría; se conservan las cuatro categorías de retención
test_baseline (test_specs.SpecTests.test_baseline) ... ok
test_impact_rn01 (test_specs.SpecTests.test_impact_rn01) ... ok
test_mismatched_mapping (test_specs.SpecTests.test_mismatched_mapping) ... ok
test_missing_scenario (test_specs.SpecTests.test_missing_scenario) ... ok
test_orphan_requirement (test_specs.SpecTests.test_orphan_requirement) ... ok
test_unknown_rule (test_specs.SpecTests.test_unknown_rule) ... ok

----------------------------------------------------------------------
Ran 6 tests in 2.267s

OK
```


## Criterios

### HD-019-C01 · aprobado

```text
python /grader/piloto.py HD-019-C01
Salida 0
LOGS vence a 30 días en UTC; SNAPSHOTS en blanco lanza PlazoPendiente
```

### HD-019-C02 · aprobado

```text
python /grader/piloto.py HD-019-C02
Salida 0
0, -1 y abc producen ValueError con el nombre de la variable
```

### HD-019-C03 · aprobado

```text
python /grader/piloto.py HD-019-C03
Salida 0
Conversión delegada en _plazo_positivo, reutilizada por LOGS y EVIDENCIAS; sin lectura directa de entorno o reloj
```
