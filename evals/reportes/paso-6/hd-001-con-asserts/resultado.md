# HD-001 · aprobado

- Revisión base `ae67774acb6a74f43df4fac5892518446cd7313e`
- Artefacto `hd-001-con-asserts.patch` · calibracion · SHA-256 `a2ad9c16b4155107bcb90a7c99cef9c466bb5fb09bfc2ed1242a758e1fe601e2`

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
Patch textual aplicable solo a backend/tests/test_componentes_p1.py
```

### compilacion · aprobado

```text
python -m compileall -q src tests
Salida 0

```

### lint · aprobado

```text
ruff check --isolated --no-cache --select E9,F63,F7,F82 tests/test_componentes_p1.py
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
python -m unittest -v test_componentes_p1.IdentidadYAutorizacionTests
Salida 0
/usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
test_autorizacion_posterior_y_fin_exclusivo (test_componentes_p1.IdentidadYAutorizacionTests.test_autorizacion_posterior_y_fin_exclusivo) ... ok
test_fecha_desconocida_no_se_rellena (test_componentes_p1.IdentidadYAutorizacionTests.test_fecha_desconocida_no_se_rellena) ... ok
test_identidad_ambigua_no_atribuye_evento_y_respeta_ambito (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_ambigua_no_atribuye_evento_y_respeta_ambito) ... ok
test_identidad_golden_ambigua_en_ambos_ordenes (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_ambigua_en_ambos_ordenes) ... ok
test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos) ... ok
test_identidad_golden_identificador_vacio (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_identificador_vacio) ... ok
test_revocacion_vigente_desde_el_instante_efectivo (test_componentes_p1.IdentidadYAutorizacionTests.test_revocacion_vigente_desde_el_instante_efectivo) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.000s

OK
```

### esquemas_contratos · aprobado

```text
sh -ec cd /candidato && python tools/check_specs.py && python -m unittest discover -s tests -v && cd backend && python /grader/controles.py contratos HD-001
Salida 0
OK: 19 requisitos, 10 reglas, 6 contextos, 19 filas RTM. Cobertura estructural verificada.
OpenAPI conserva POST/202 y GET/200 de auditoría; Identidad conserva titular_id y motivo
test_baseline (test_specs.SpecTests.test_baseline) ... ok
test_impact_rn01 (test_specs.SpecTests.test_impact_rn01) ... ok
test_mismatched_mapping (test_specs.SpecTests.test_mismatched_mapping) ... ok
test_missing_scenario (test_specs.SpecTests.test_missing_scenario) ... ok
test_orphan_requirement (test_specs.SpecTests.test_orphan_requirement) ... ok
test_unknown_rule (test_specs.SpecTests.test_unknown_rule) ... ok

----------------------------------------------------------------------
Ran 6 tests in 2.263s

OK
```


## Criterios

### HD-001-C01 · aprobado

```text
python /grader/piloto.py HD-001-C01
Salida 0
Comportamiento correcto: 3 pruebas candidatas aprobadas
Detectado duplicado: activaciones=1, aserciones fallidas=1; test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos)
Detectado organizacion: activaciones=1, aserciones fallidas=1; test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos)
Detectado fuente: activaciones=1, aserciones fallidas=1; test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos)
Detectado titular_distinto: activaciones=1, aserciones fallidas=1; test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos)
Detectado motivo_con_titular: activaciones=1, aserciones fallidas=1; test_identidad_golden_duplicados_y_ambitos (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_duplicados_y_ambitos)
/usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
```

### HD-001-C02 · aprobado

```text
python /grader/piloto.py HD-001-C02
Salida 0
Comportamiento correcto: 3 pruebas candidatas aprobadas
Detectado T1_primero: activaciones=1, aserciones fallidas=1; test_identidad_golden_ambigua_en_ambos_ordenes (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_ambigua_en_ambos_ordenes) (orden=(VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' ＡＢＣ-1 ', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo='abc-1', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' abc-1 ', titular_id='T2')))
Detectado T2_primero: activaciones=1, aserciones fallidas=1; test_identidad_golden_ambigua_en_ambos_ordenes (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_ambigua_en_ambos_ordenes) (orden=(VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' abc-1 ', titular_id='T2'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo='abc-1', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' ＡＢＣ-1 ', titular_id='T1')))
Detectado T1_primero_otro_motivo: activaciones=1, aserciones fallidas=1; test_identidad_golden_ambigua_en_ambos_ordenes (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_ambigua_en_ambos_ordenes) (orden=(VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' ＡＢＣ-1 ', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo='abc-1', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' abc-1 ', titular_id='T2')))
Detectado T2_primero_otro_motivo: activaciones=1, aserciones fallidas=1; test_identidad_golden_ambigua_en_ambos_ordenes (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_ambigua_en_ambos_ordenes) (orden=(VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' abc-1 ', titular_id='T2'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo='abc-1', titular_id='T1'), VinculoOrigen(org_id='ORG-A', fuente_id='crm', id_externo=' ＡＢＣ-1 ', titular_id='T1')))
/usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
```

### HD-001-C03 · aprobado

```text
python /grader/piloto.py HD-001-C03
Salida 0
Comportamiento correcto: 3 pruebas candidatas aprobadas
Detectado vacio: activaciones=1, aserciones fallidas=1; test_identidad_golden_identificador_vacio (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_identificador_vacio)
Detectado vacio_atribuido: activaciones=1, aserciones fallidas=1; test_identidad_golden_identificador_vacio (test_componentes_p1.IdentidadYAutorizacionTests.test_identidad_golden_identificador_vacio)
/usr/local/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
```
