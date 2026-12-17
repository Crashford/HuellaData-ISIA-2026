# Cobertura de backend · Paso 13

**Revisión medida** · Rama `entregable-3`, HEAD `bc71ea7bf86a9b5f7326b8412cd7ed5898e664d4`. Se incluyeron el cambio H-01 en `gemini.py` y `recomendaciones.py`, las comprobaciones locales de los Pasos 9 y 10 en cinco archivos de `backend/tests`, la separación de roles de SD-06 en `compose.yaml` y el nuevo `backend/src/roles_db.py`. El manifiesto identifica los archivos modificados o nuevos que entraron y conserva los SHA-256 de los insumos. [Manifiesto de revisión](paso-13/revision.txt)

## Resultado y criterio adoptado para el informe

**Umbral del 80 %** · Se adopta **cobertura de sentencias en todo `backend/src`** para el informe. El denominador incluye reglas de negocio, servicios que las ejecutan, transporte, persistencia y aprovisionamiento. Es el mismo alcance de código e instrumentación del Paso 1. Las ramas y la cobertura combinada se presentan como diagnósticos adicionales. La cobertura de escenarios Gherkin se registra por separado.

| Métrica | Paso 1 · 13d5927 | Paso 13 · bc71ea7 + cambios locales | Lectura |
| --- | ---: | ---: | --- |
| Sentencias ejecutadas / instrumentables | 1 611/1 759 · 91,59 % | **1 634/1 838 · 88,90 %** | Supera el 80 % con el criterio adoptado. |
| Ramas tomadas / posibles | 336/440 · 76,36 % | **345/468 · 73,72 %** | Evidencia adicional de rutas alternativas. |
| Sentencias más ramas ejecutadas / total de ambas | 1 947/2 199 · 88,54 % | **1 979/2 306 · 85,82 %** | Cobertura combinada de Coverage.py. |

La suite instrumentada descubrió **72 casos**, con **71 aprobados, 0 fallidos y 1 omitido** en **104,880 s**. T029 requiere un proveedor real y se omitió al dejar vacías las variables de Gemini. El arranque de SD-06 comprobó el aprovisionamiento fuera de la suite instrumentada. Por eso `roles_db.py` sigue incluido en el denominador y registra 0/73 sentencias en esa suite. El mayor número de sentencias ejecutadas coexiste con un denominador mayor que el del Paso 1. [Resultados por archivo](paso-13/coverage.txt) · [JSON de Coverage.py](paso-13/coverage.json) · [Salida de las pruebas](paso-13/backend-unittest.txt) · [Paso 1](../../skills/bitacora-entregable-3.md#paso-1--diagnóstico-de-la-línea-base)

## Reproducción

Desde la raíz en PowerShell 7 con Docker Compose:

```powershell
& ./reports/coverage/reproducir.ps1 -Proyecto huelladata-e3-cobertura -Salida reports/coverage/medicion-local
```

El comando exige proyecto y directorio de salida nuevos, genera credenciales sintéticas distintas y usa un archivo de entorno temporal vacío. Arranca todos los servicios con `docker compose up --build -d --wait --wait-timeout 120`, comprueba los endpoints de API, frontend y proxy, y ejecuta la suite en un contenedor del migrador. Este rol permite que el arnés cree sus esquemas de prueba. El proyecto y el volumen se retiran al terminar. La configuración privada del usuario queda fuera de la corrida.

Se usaron Docker 29.8.1, Compose 5.5.1, PostgreSQL 16.13, Python 3.12.16, HTTPX 0.28.1 y Coverage.py 7.18.0. La [configuración](coverage.ini) conserva `source = src`, `branch = True`, `patch = subprocess, _exit` y `sigterm = True`. [El instrumento](medir.py) ejecuta `python -m coverage run -m unittest discover -s tests -v`, combina los fragmentos mediante `python -m coverage combine` y genera JSON y texto con `python -m coverage json` y `python -m coverage report --precision=2`. Antes de combinar se comprobaron **40 fragmentos**, con líneas del worker en 36 y del servidor MCP en 40. Los fragmentos pueden compartir módulos. [Instrumentación](paso-13/instrumentacion.json)

**Arranque verificado** · API `/health` 200 con PostgreSQL operativo, frontend `/` 200 y proxy del frontend `/api/health` 200. `roles-db` y `migraciones` finalizaron con código 0. La suite corre con PostgreSQL y un volumen aislados. [Salida sanitizada de Compose y HTTP](paso-13/arranque.txt)
