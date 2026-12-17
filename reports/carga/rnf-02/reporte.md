# HuellaData · RNF-02 · Ensayo del worker

Corrida del **16 de diciembre de 2026 (Bogotá)**, rama `entregable-3`, revisión del producto `ae67774acb6a74f43df4fac5892518446cd7313e`. Corrida `c5bd10671fc545bfad0e808cb8d73d83`. [Método y reproducción](../../../tools/carga/RNF-02.md).

| Perfil requerido | Condiciones reales | Aceptadas y terminales | P95 ≤ 90 s | P99 ≤ 180 s | Veredicto |
|---|---|---|---:|---:|---|
| 30 auditorías, 100 eventos y hasta 20 documentos de dos páginas por auditoría, dos workers | 30 auditorías, 100 eventos y 20 registros documentales ya estructurados por auditoría. Dos workers activos. Se procesaron 0 documentos y 0 páginas. | 30 aceptadas con `202` e ID coincidente en PostgreSQL. 30 `COMPLETADA` en plazo. | **1,602233 s** (29/30) | **1,617405 s** (30/30, máximo) | Bajo ambos umbrales para el flujo sintético medido. **Evidencia parcial. Aceptación formal pendiente de extracción documental.** |

## Auditorías y volumen observado

| Verificación | Resultado |
|---|---:|
| Solicitudes no aceptadas | 0 |
| Terminales `FALLIDA` | 0 |
| Terminales `COMPLETADA_PARCIAL` | 0 |
| Aceptadas sin terminal en plazo | 0 |
| Terminales observadas fuera de plazo | 0 |
| Eventos capturados, sellados y evaluados | 3 000 en cada etapa, 100 por auditoría, con coincidencia exacta de IDs |
| Registros estructurados capturados, sellados y referenciados en las evaluaciones | 600 en cada etapa, 20 por auditoría, con coincidencia de IDs y referencias |
| Documentos y páginas procesados | 0 y 0 |
| Finalizaciones informadas en los logs de cada worker | 12 en la réplica 1 y 18 en la réplica 2 |

El mínimo observado fue 0,701512 s. La población del cálculo contiene las 30 duraciones terminales. El criterio también incluye los fallos terminales en plazo cuando aparecen. Cada fila permite recalcular la diferencia entre las marcas `AuditoriaSolicitada.ocurrido_en` y `auditorias.terminada_en` del mismo ID. La base recién migrada tenía 0 auditorías. Se programó un POST/s, con 29,000111 s entre el primero y el último y separaciones observadas de 0,999772 a 1,000190 s. Se realizaron tres sondeos con pausas de 0,5 s y plazo de 240 s tras el último POST. El retardo del sondeo afectó cuándo se detectaron las finalizaciones y quedó fuera de las latencias registradas.

## Desviación documental y entorno

El [worker](../../../backend/src/auditoria/agente.py#L41) consulta historiales por titular a través de MCP. El [servidor de fuentes](../../../backend/src/integraciones/servidor_mcp.py#L72) devuelve registros que ya incluyen finalidad, vigencia y referencia de evidencia. El [evaluador](../../../backend/src/auditoria/evaluacion_snapshot.py#L50) los valida mediante `RegistroDocumental` y resuelve la autorización. La medición cubre este recorrido real del prototipo y no incluye lectura de páginas ni extracción. Gemini quedó deshabilitado.

Se usaron PostgreSQL 16.13, Python 3.12.16, FastAPI 0.168.1, Uvicorn 0.57.0 y psycopg 3.3.10. Los servicios tuvieron cuotas agregadas de 4 CPU y 8 GiB en una VM Linux Docker compartida con 16 CPU y 16 615 927 808 bytes de RAM. El cliente se ejecutó en un contenedor separado. La configuración efectiva y los IDs de imagen están registrados. Compose arrancó después de iniciar Docker Desktop y retiró los recursos al final.

## Evidencia

- [Muestras por auditoría](muestras.jsonl) · SHA-256 `22e6384891b1b6c1e0a67d5b5acd28e741ddb3e224f70bf2ed7f1ecb568d9fed`.
- [Resumen de la corrida](resumen.json) y [versiones, cuotas y uso de los workers](entorno.txt).
- [Fixture sintético](fixture.json) · SHA-256 `adfadba3879c791305c20b70148f436b448de934bb3a40678095d3332a9d04f0`.

`python tools/carga/ensayo_auditoria.py --recalcular reports/carga/rnf-02/muestras.jsonl` reproduce el resumen de medición sin Docker. La comprobación independiente cotejó los 30 IDs, el volumen por etapa y las duraciones calculadas a partir de las marcas persistidas.
