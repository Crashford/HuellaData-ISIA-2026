# SDD — especificación v0.1.0

Propuesta para aprobación. API: POST /fuentes, POST /politicas/versiones, POST /auditorias (202, Idempotency-Key), GET /auditorias/{id}, GET /hallazgos, POST /hallazgos/{id}/revisiones, GET /auditorias/{id}/paquete. 401 sin sesión, 403 rol insuficiente, 404 fuera de organización, 409 clave repetida con hash distinto. No hay endpoint de escritura en sistemas origen. Resultado por evento/regla con estado, evidencia, cobertura, versión y riesgo preliminar.

## Funcionales
| ID | Contexto | Requisito | Reglas |
|---|---|---|---|
| RF-01 | BC-01,BC-03 | Correlacionar titulares por identificadores normalizados sin fusionar conflictos. | RN-01,RN-09 |
| RF-02 | BC-02 | Importar autorizaciones documentales y extraer finalidad y vigencia con citas o abstención; conservar versiones. | RN-03,RN-06,RN-08 |
| RF-03 | BC-03 | Consultar fuentes mediante MCP de solo lectura y registrar eventos, cobertura y errores. | RN-04,RN-09,RN-10 |
| RF-04 | BC-04 | Publicar políticas inmutables y excepciones documentadas con aprobación y alcance. | RN-05,RN-08 |
| RF-05 | BC-05 | Detectar finalidad no autorizada sobre eventos efectivos. | RN-02,RN-04,RN-05 |
| RF-06 | BC-05 | Evaluar autorización previa y revocación efectiva usando cronología del evento. | RN-03,RN-04,RN-05 |
| RF-07 | BC-05 | Distinguir datos insuficientes, ausencia de evidencia con cobertura completa y operación autorizada. | RN-01,RN-04 |
| RF-08 | BC-04,BC-06 | Recuperar normas y políticas versionadas con RAG y generar recomendaciones con citas o abstención. | RN-06,RN-09 |
| RF-09 | BC-05 | Orquestar auditoría asíncrona idempotente mediante agente servidor. | RN-08,RN-10 |
| RF-10 | BC-06 | Revisar hallazgos y registrar decisión motivada y acción correctiva propuesta. | RN-07,RN-09 |
| RF-11 | BC-05 | Exportar paquete minimizado y reproducir resultados de reglas sin LLM desde snapshot y hash verificados. | RN-08,RN-09 |
| RF-12 | BC-01,BC-03,BC-06 | Autorizar acceso por organización y rol; denegar escrituras MCP y ocultar datos crudos. | RN-09 |

## No funcionales
| ID | Contexto | Requisito | Reglas |
|---|---|---|---|
| RNF-01 | BC-05 | API de lectura/encolado: P95 <= 300 ms y P99 <= 600 ms a 20 RPS, 10 min. | RN-10 |
| RNF-02 | BC-05 | Auditoría asíncrona de 100 eventos y hasta 20 documentos de 2 páginas: P95 <= 90000 ms y P99 <= 180000 ms, 30 ejecuciones, dos workers. | RN-10 |
| RNF-03 | BC-05 | Throughput >= 20 respuestas exitosas/s con 5xx <= 1% a 22 RPS ofrecidas durante 10 min. | RN-10 |
| RNF-04 | BC-05 | Disponibilidad API >= 99.5% mensual con sondas por minuto, lectura/encolado independientes de IA. | RN-10 |
| RNF-05 | BC-03,BC-05 | Hasta 3 intentos totales en 300 s; RPO 0 para trabajos confirmados ante reinicio de worker; RTO <= 300 s después de restaurar dependencia. | RN-10 |
| RNF-06 | BC-01,BC-03,BC-06 | Denegar 100% de 20 intentos cruzados y 10 escrituras MCP; cero identificadores crudos o secretos en logs y prompts de prueba. | RN-09 |
| RNF-07 | BC-04,BC-06 | 100% de 30 afirmaciones críticas con cita comprobable o abstención y 0 decisiones jurídicas automáticas. | RN-06,RN-07 |

## Medición
Entorno propuesto 4 vCPU, 8 GB RAM, 2 workers, PostgreSQL y modelo identificado (hardware adicional si local); registrar versiones, carga, muestra, errores y proveedor. P95/P99 rango más cercano; reportar fallos aparte; no excluir estados terminales fallidos en reporte. 80% lectura/20% encolado; medir disponibilidad mediante sonda de lectura y encolado, timeout 2 s. RNF-05 timeout 30 s y backoff 15/30 s; RPO limitado a reinicio de worker. Las metas no son mediciones. Cada ID enlaza escenarios Gherkin en RTM.
