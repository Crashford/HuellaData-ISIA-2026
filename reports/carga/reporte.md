# HuellaData · Ensayos locales de RNF-01 y RNF-03

Fecha local 2026-12-15 (Bogotá), rama `entregable-3`, backend del commit `13d592781950a6b56f029b8c52c6b6cc5a95b34a`. Ver [perfil, definiciones y reproducción](../../tools/carga/README.md).

| Requisito | Objetivo | Resultado medido | Veredicto |
|---|---|---|---|
| RNF-01 | 20 RPS durante 600 s, P95 ≤ 300 ms y P99 ≤ 600 ms | 20,0000 RPS, P95 **56,0857 ms**, P99 **79,2836 ms**. 12 000 respuestas completas. | Cumple el perfil y los umbrales en Compose local. |
| RNF-03 | 22 RPS durante 600 s, ≥ 20 éxitos/s y ≤ 1 % de 5xx | 22,0000 RPS ofrecidas, **21,9333 éxitos/s**, **0 % de 5xx** sobre 13 160 respuestas con código. | Cumple el perfil y los umbrales en Compose local. |

## Volumen y errores HTTP

| Ensayo | Llegadas previstas | Enviadas dentro de ventana | Sin enviar | Envíos tardíos | Éxitos dentro de ventana | Éxitos en drenaje | Timeouts | 5xx |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| RNF-01 | 12 000 | 12 000 | 0 | 0 | 12 000 | 0 | 0 | 0/12 000 (0 %) |
| RNF-03 | 13 200 | 13 200 | 0 | 0 | 13 160 | 0 | 40 | 0/13 160 (0 %) |

| Ensayo | Ruta | Previstas / enviadas | Códigos HTTP | Timeouts |
|---|---|---:|---|---:|
| RNF-01 | `GET /auditorias/{id}` | 4 800 / 4 800 | 4 800 × `200` | 0 |
| RNF-01 | `GET /auditorias/{id}/trazas?etapa=P1&limite=20` | 4 800 / 4 800 | 4 800 × `200` | 0 |
| RNF-01 | `POST /auditorias` | 2 400 / 2 400 | 2 400 × `202` | 0 |
| RNF-03 | `GET /auditorias/{id}` | 5 280 / 5 280 | 5 265 × `200` | 15 |
| RNF-03 | `GET /auditorias/{id}/trazas?etapa=P1&limite=20` | 5 280 / 5 280 | 5 261 × `200` | 19 |
| RNF-03 | `POST /auditorias` | 2 640 / 2 640 | 2 634 × `202` | 6 |

RNF-01 midió 600 s de ventana y 600,0007 s en el reloj monotónico incluyendo el drenaje. El retraso máximo del planificador fue 3,7536 ms. Se verificaron 2 400 IDs de alta distintos. Se observaron hasta cuatro solicitudes enviadas y aún sin finalizar de forma simultánea. No hubo errores HTTP o de transporte, timeouts, llegadas perdidas ni respuestas incompletas. Los puestos de los percentiles fueron 11 400 y 11 880 de 12 000, respectivamente.

RNF-03 midió 600 s de ventana y 600,0009 s incluyendo el drenaje. El retraso máximo del planificador fue 30,2738 ms y se observaron hasta 45 solicitudes enviadas y pendientes de respuesta. Se recibieron 2 634 IDs de alta distintos. Los 40 timeouts fueron solicitudes enviadas entre los segundos 65 y 69 de la ventana (0,3030 % de 13 200). El cliente no recibió un código HTTP para esas solicitudes. No hubo 4xx, 5xx ni otras incidencias del cliente. Una revisión de los logs de API y PostgreSQL alrededor de la ráfaga no encontró mensajes coincidentes con los filtros de error consultados. Los cuatro contenedores del sistema se observaron sin reinicios ni OOM. La causa de los timeouts queda abierta.

| Estado en PostgreSQL después de la ventana | RNF-01 | RNF-03 |
|---|---:|---:|
| `COMPLETADA_PARCIAL` | 333 | 194 |
| `EN_CURSO` | 992 | 1 024 |
| `PENDIENTE` | 1 076 | 1 423 |
| Total, incluida la semilla | 2 401 | 2 641 |

Estos estados reflejan el rezago de la cola bajo el flujo de nuevas auditorías. `EN_CURSO` puede incluir intentos aplazados. Los `202` verifican aceptación del trabajo y su referencia. En RNF-03, el total persistido coincide con las 2 640 altas enviadas más la semilla, mientras el throughput del cliente sigue contando únicamente los `202` verificados dentro de la ventana.

## Entorno y evidencia

Las corridas usan bases PostgreSQL 16.13 nuevas, una API y dos workers. Las cuotas suman 4 CPU y 8 GiB en el sistema bajo prueba. La VM Linux de Docker Desktop tenía 16 CPU y 16 615 940 096 bytes de RAM. El generador estuvo en otro contenedor en la misma red con su propia cuota. Estas condiciones reproducen el presupuesto nominal de recursos mediante límites de contenedor en una VM compartida. El escenario usa Gemini deshabilitado, dos rutas de lectura sobre una semilla sintética precalentada y el cuerpo de solicitud de A/B/C para las altas. La aceptación se limita a este perfil local.

- **RNF-01** — [Resumen](rnf-01/resumen.json), [entorno](rnf-01/entorno.txt) y [12 000 muestras JSONL comprimidas](rnf-01/muestras.jsonl.gz). SHA-256 de las muestras `886195f6d552ec447b9f3f4cbe87f3cc2914d801f788568d46f7e36fdeda743b`.
- **RNF-03** — [Resumen](rnf-03/resumen.json), [entorno](rnf-03/entorno.txt) y [13 200 muestras JSONL comprimidas](rnf-03/muestras.jsonl.gz). SHA-256 de las muestras `d3dfca2eb669e9cf4a46c42c3b74828bcd15b27f96d1b3e32b319db7328e5791`.

En la verificación independiente se reconstruyeron desde las muestras los ordinales y la mezcla, los conteos de envío y éxito, el denominador de 5xx, los percentiles y la unicidad de las altas. También se ejecutó `--recalcular` para las dos corridas y los resultados coincidieron campo por campo con `medicion` en cada `resumen.json`.
