# Golden Dataset · HuellaData

[`golden_dataset.jsonl`](golden_dataset.jsonl) reúne **20 tareas y 47 criterios** para evaluar propuestas de código y pruebas generadas por IA. Usa el español del repositorio y se apoya en los [requisitos](../docs/specs/requisitos.md), los [escenarios Gherkin](../docs/specs/features/), la [especificación y los contratos](../specs/001-prototipo-auditoria/), los módulos y las pruebas de backend. El piloto automatiza seis criterios en HD-001 y HD-019.

| Categoría | Tareas | Ejemplos de cobertura |
|---|---:|---|
| `regla_negocio` | 5 | Correlación, excepciones, revocación, evidencia de publicidad y abstención. |
| `correccion` | 5 | Cursor CRM, idempotencia, cierre concurrente, adaptación documental y expiración. |
| `caso_borde` | 5 | Aislamiento HTTP, versiones históricas, paginación, reentrega y fallo del proveedor. |
| `refactorizacion` | 5 | Paginación compartida, selección de cobertura, validación de citas, retención y utilidades de prueba. |

## Formato y entrega al agente

Cada línea UTF-8 es un objeto JSON independiente. Las rutas usan `/` y se resuelven desde la raíz del repositorio.

| Campo | Contenido |
|---|---|
| `id`, `categoria`, `titulo` | Identidad estable de la tarea y agrupación. |
| `origen` | `tipo`, explicación breve en `nota` e identificadores de `requisitos` vinculados. La lista puede quedar vacía para un refactor de infraestructura sin un RF directo. |
| `agente` | `prompt` autónomo, `contexto`, `referencias` visibles, tipo de `artefacto`, archivos y restricciones de `alcance`, e `insumos` que el evaluador debe entregar antes de iniciar. |
| `referencia_grader.criterios` | Lista reservada al evaluador. Cada criterio tiene un ID como `HD-003-C02`, precondición o entrada, resultado observable en `esperado` y un objeto `verificacion`. |
| `verificacion` | Método (`asercion`, `comando` o `rubrica`), estado operativo, procedimiento y `requiere_insumos` con los IDs de las dependencias. `comando` incluye además la invocación exacta. |

Para cada evaluación, entregar al agente `id`, `categoria`, `titulo` y `agente`, junto con un árbol de trabajo aislado de la revisión base y los artefactos visibles de `insumos`. Las referencias son fuentes que el agente puede consultar. Excluir `evals/golden_dataset.jsonl` y cualquier material del grader del árbol visible al agente. La separación dentro del JSONL define la entrega y no restringe por sí sola el acceso al oráculo. En una ejecución futura, registrar la revisión y el artefacto inicial de cada tarea para que las comparaciones sean reproducibles.

El origen distingue un `contrato_vigente`, una `cobertura_adicional`, un `comportamiento_a_preservar`, una `brecha_documentada` y una `regresion_hipotetica`. **HD-009** parte de la brecha documental RF-02 y limita su alcance al adaptador puro de una salida sintética estructurada. Su ejemplo tiene datos en línea y su posible implementación no demostraría extracción documental real. En **HD-006, HD-007, HD-008 y HD-010** la copia con la regresión intencional es un insumo pendiente. `agente.insumos` describe qué variante debe recibir el agente y `requiere_insumos` bloquea sus criterios hasta que se prepare y se compruebe que falla en la condición indicada. Esas variantes están diseñadas para copias aisladas de evaluación.

## Verificación prevista

- **Aserción** (`por_implementar`) describe el fixture, la operación a ejecutar y los observables. El estado de diseño del JSONL se conservó y la disponibilidad efectiva de cada control se consulta en el catálogo del grader.
- **Comando** (`comando_existente`) remite a la suite de contrato de P1 con PostgreSQL aislado, siguiendo el [README del proyecto](../README.md). Es una referencia de verificación para el patch futuro.
- **Rúbrica** (`revision_por_implementar`) describe verificaciones concretas sobre un diff, como una sola definición del cálculo de filas y dos usos en endpoints. Los cinco criterios indican qué evidencia debe citar quien evalúe. La rúbrica general y su calibración quedan pendientes.

## Validación estructural

Ejecutar desde la raíz con Python 3.11 o posterior:

```powershell
python evals/validar_dataset.py
```

El validador comprueba sintaxis JSONL, campos obligatorios, al menos 20 tareas, presencia de las cuatro categorías, IDs únicos, referencias a archivos existentes, directorios de destino válidos y vínculos entre criterios e insumos pendientes. El único destino futuro de código con archivo aún ausente es `backend/src/autorizaciones/extraccion.py`, permitido en HD-009. La validación contabiliza tareas y criterios.

## Ejecutar el grader determinista

Desde la raíz, con Git, Python 3.11 o posterior y Docker Linux activo:

```powershell
docker build -f evals/Dockerfile.grader -t huelladata-grader:e3 evals
python evals/grader.py --base ae67774 --tarea HD-001 `
  --artefacto evals/calibracion/hd-001-con-asserts.patch --origen calibracion `
  --salida evals/reportes/repeticion/hd-001-con-asserts
python evals/grader.py --catalogo
```

Para una propuesta nueva, usar `--artefacto` con un patch textual en formato Git y omitir `--origen calibracion`. El patch debe aplicar a la revisión identificada por `--base` e incluir únicamente archivos permitidos por `agente.alcance.archivos`. El piloto admite altas de archivos de texto y modificaciones. Los renombres, copias, bajas, cambios de modo y binarios quedan fuera de su formato. La revisión debe contener el código y las referencias pertinentes de HuellaData. Se guardan `resultado.json` y `resultado.md`. Use un directorio de salida nuevo si desea conservar una corrida previa.

El grader resuelve el commit con Git, extrae el árbol versionado a dos directorios temporales y aplica el patch en uno de ellos. Las comprobaciones se ejecutan con solo lectura, sin red, sin credenciales Gemini, sin directorio `.git` del anfitrión y sin el socket Docker dentro del contenedor. El oráculo se monta por separado y el evaluador conserva el árbol base. El piloto valida propuestas de desarrollo. No acredita resistencia a pruebas deliberadamente adversariales que inspeccionen o manipulen su propio proceso de evaluación.

| Control | Implementación y alcance |
|---|---|
| Alcance | `git apply --numstat`, contraste con el dataset, comprobación de aplicabilidad y aplicación en copia. |
| Compilación | `python -m compileall -q src tests` en el backend. |
| Lint | Ruff fijado en la imagen, reglas `E9,F63,F7,F82` sobre Python modificado. No había configuración de lint de backend en el repositorio. El perfil cubre errores de sintaxis y nombres, no estilo completo. |
| Arquitectura | AST de imports absolutos y relativos sobre `backend/src`. No admite dependencias internas hacia API, worker, pruebas o evals. Comprueba la independencia directa del núcleo, identidad, autorizaciones, configuración, políticas y motor, frente a los adaptadores enumerados en `verificadores/controles.py`. La importación existente de `Cobertura` por el motor se conserva como excepción tipada. Reproducción P2 tampoco puede importar directamente el agente, MCP, RAG, Gemini o los adaptadores de red enumerados. Estas reglas del grader se derivaron de la [arquitectura del monolito](../docs/specs/arquitectura.md), las [responsabilidades y límites de P2](../specs/001-prototipo-auditoria/plan.md) y los imports de la revisión base. El control no resuelve imports dinámicos ni dependencias transitivas. |
| Unitarias | `unittest` sobre `IdentidadYAutorizacionTests` o `RetencionTests`, según la tarea. Las familias escogidas no requieren PostgreSQL. |
| Esquemas y contratos | Los dos comandos de [CI documental](../.github/workflows/specs.yml) y aserciones del grader sobre OpenAPI y los campos de identidad o las categorías de retención. Las rutas y códigos se toman del [contrato HTTP](../specs/001-prototipo-auditoria/contracts/api.md). |

### Criterios ejecutables del piloto

| Tarea | Criterios | Comprobación controlada por el grader |
|---|---|---|
| HD-001 · pruebas | `HD-001-C01`, `HD-001-C02`, `HD-001-C03` | Verifica el contrato de identidad y ejecuta solo métodos de prueba añadidos o modificados por el patch. Deben pasar en el estado correcto y fallar por aserción cuando se altera el resultado de cada control sintético. Los controles cubren duplicado y ámbito, conflicto en ambos órdenes e identificador vacío. Se comprueba que se activó cada control, y un error de ejecución no cuenta como detección. |
| HD-019 · refactor y pruebas | `HD-019-C01`, `HD-019-C02`, `HD-019-C03` | Prueba el límite UTC y el plazo ausente, rechaza `0`, `-1` y `abc` con el nombre de variable, y comprueba con AST y una llamada observada la delegación de la conversión. C03 se operacionaliza en el piloto como una función de módulo que hace la conversión, admite los valores explícitos de dos categorías y no contiene una lectura directa de entorno o reloj. |

El [catálogo del piloto](reportes/paso-6/catalogo.json) separa `ejecutable`, `pendiente_automatizacion`, `pendiente_insumo` y `reservado_rubrica` por ID. Un criterio reservado a rúbrica se informa como `no_aplicable` al grader determinista y no se da por satisfecho. Un control requerido sin ejecutar bloquea la aprobación. Los códigos de salida son `0` para aprobado, `1` para rechazado y `2` para bloqueado. El rechazo tiene prioridad si hay un incumplimiento comprobado y también hay controles bloqueados.

Las [referencias y el resumen de calibración](reportes/paso-6/README.md) conservan los resultados de patches deliberados para el piloto. Las cuatro variantes pendientes del dataset quedan para otro bloque.

## Evaluar con el juez por rúbrica

La [rúbrica versionada](rubrica_juez.v1.json) usa puntajes enteros de 0 a 3. Se aprueba cuando **cada criterio aplicable alcanza al menos 2**. `CAL` aplica a cambios de código o refactorización. `LEG`, `BOR` y `ASE` aplican también a patches de pruebas. Los criterios ajenos al tipo se registran como `null` con su motivo. Una aserción que también pasa con el resultado incorrecto, o un mock que sustituye la decisión y solo confirma su propia salida, obtiene `ASE = 0` cuando es la única comprobación pertinente del resultado central.

El juez verifica que el patch aplica y respeta el alcance en una copia temporal del commit. Envía el prompt y contexto visible de la tarea, el patch, la rúbrica y los archivos de referencia autorizados desde la revisión base. El modelo no recibe resultados del grader determinista ni los criterios privados del dataset. Sus instrucciones se envían por separado del material a revisar. El resultado estructurado exige un puntaje y una justificación por criterio aplicable, con una a cinco anclas del contexto. Se enumeran hasta 150 líneas citables del patch y seis por archivo de referencia. El juez local resuelve el ancla en ruta, línea y extracto literal, y calcula el veredicto. Si falta evidencia o una cita no existe, no emite veredicto. No ejecuta el patch ni guarda el prompt o el cuerpo bruto de Gemini. El contexto completo tiene un límite de 160 000 bytes. [Salida estructurada de Gemini](https://aistudio.google.com/docs/structured-output?generate-content=true)

### Ejecutar ambos graders para el mismo patch

Desde la raíz en PowerShell, con Docker para el grader determinista y Python 3.11 o posterior para el juez. Para el modo real, exporte `GEMINI_API_KEY` y `GEMINI_MODEL` al entorno de la sesión por el mecanismo local del equipo. Si usa `.env` con los valores simples de la plantilla, puede cargar únicamente esas dos variables con el siguiente bloque. Mantenga `.env` fuera del control de versiones.

```powershell
foreach ($nombre in 'GEMINI_API_KEY','GEMINI_MODEL') {
  if ([Environment]::GetEnvironmentVariable($nombre)) { continue }
  $patron = '^\s*(?:export\s+)?' + $nombre + '\s*=\s*(.*?)\s*$'
  $registro = Get-Content -LiteralPath .env | Where-Object { $_ -match $patron } | Select-Object -Last 1
  if ($registro -match $patron) {
    $valor = $Matches[1]
    if ($valor -match '^["'']([^"'']*)["''](?:\s+#.*)?$') { $valor = $Matches[1] }
    else { $valor = ($valor -split '\s+#',2)[0].Trim() }
    [Environment]::SetEnvironmentVariable($nombre,$valor)
  }
}

$patch = 'evals/calibracion/hd-001-con-asserts.patch'
python evals/grader.py --base ae67774 --tarea HD-001 --artefacto $patch `
  --origen calibracion --salida evals/reportes/repeticion/m01-determinista
python evals/juez.py --base ae67774 --tarea HD-001 --artefacto $patch `
  --determinista evals/reportes/repeticion/m01-determinista/resultado.json `
  --salida evals/reportes/repeticion/m01-juez.json
```

Aunque el determinista rechace el patch, el juez puede revisarlo si el artefacto está dentro del alcance. `--determinista` es opcional. Al usarlo, se cotejan revisión, tarea y huella del patch antes de adjuntar el resultado. Cada JSON conserva ambos veredictos y marca `acuerdo`, `desacuerdo` o `no_comparable`. El juez devuelve `0` si aprueba, `1` si rechaza y `2` si no hay veredicto. Estados como `pendiente_configuracion`, `llamada_fallida`, `respuesta_invalida` y `respuesta_incompleta` se distinguen en el reporte. El modo `--simular <respuesta.json>` omite la red y usa el mismo validador. Resultados simulados quedan identificados y fuera de toda comparación con el modelo real.

Para los tres casos de calibración, consulte `calibracion/muestra_juez.json` para obtener los IDs y patches y use `reportes/paso-6/<nombre-del-patch-sin-extension>/resultado.json` como reporte determinista. Las pruebas locales se ejecutan con `python -m unittest discover -s evals -p test_juez.py -v`. Los [resultados y las simulaciones](reportes/paso-7/README.md) documentan qué se ejecutó con Gemini y qué solo se comprobó localmente.

### Revisión humana ciega y cálculo de acuerdo

Entregar únicamente el [paquete ciego](calibracion_humana/) o regenerarlo con `python evals/acuerdo_juez.py preparar --salida <directorionuevo>`. Contiene los mismos tres patches con nombres neutros, sus tareas, la rúbrica y `hoja.csv`. Las personas revisan con independencia y conservan sus hojas individuales. Cada fila completada registra `estado=real`, quién revisó, fecha ISO con zona, puntajes `0`–`3` o `NA`, y evidencia por criterio. Si hay diferencias, conservar las hojas iniciales y agregar una fila `tipo_revision=consenso` firmada por quien moderó, con fecha y explicación en `resolucion`. No hay consenso automático por promedio.

```powershell
python evals/acuerdo_juez.py calcular --hoja evals/calibracion_humana/hoja.csv `
  --modelo evals/reportes/paso-7/real/m01.json evals/reportes/paso-7/real/m02.json evals/reportes/paso-7/real/m03.json `
  --salida evals/reportes/repeticion/acuerdo.json
```

Para calcular con resultados reales del equipo, pasar a `--hoja` las rutas a todas las hojas individuales y de consenso completadas. Solo se forman pares por tarea, revisión base, huella del patch, tipo de artefacto, versión y huella de la rúbrica. El acuerdo de veredictos divide coincidencias exactas por pares evaluables. Por criterio, divide puntajes iguales por pares que puntuaron ese criterio en ambos lados y reporta los casos `NA` por separado. Una revisión humana individual da una puntuación para su artefacto; varias se usan cuando coinciden o cuando el equipo registra el consenso. Simulaciones, llamadas inválidas y diferencias humanas sin resolver quedan fuera de los denominadores. Los resultados deterministas quedan como evidencia adicional en cada par. Con denominador cero, la proporción se guarda como `null`.
