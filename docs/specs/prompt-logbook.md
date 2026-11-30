# Bitácora GenAI
## Interacciones efectivamente observadas
1. Usuario: «Revisa esta idea dada por un compañero: HuellaData - Auditor inteligente de autorizaciones de datos personales» y descripción del cruce ERP/CRM/POS. Técnica: contexto de dominio y restricciones de asignatura. Respuesta: propuesta de auditoría retrospectiva, arquitectura, reglas, revisión humana. Riesgo detectado: existencia de competidores y falta de evidencia de operaciones si solo hay registros de cliente.
2. Usuario: «Bueno, entonces vamos por HuellaData». Técnica: refinamiento de contexto y selección del dominio. Resultado: nueva línea base con eventos fechados, cobertura y excepción verificada; búsqueda pública de Ley 1581, Decreto 1074 y competidores. Se rechazó equiparar ausencia de autorización con infracción automática. Se ejecutaron verificaciones estructurales locales, ver evidencia/validacion.txt.

## Iteraciones propuestas (aún no ejecutadas como conversaciones independientes)
| Técnica | Prompt inicial propuesto | Riesgo esperado | Prompt refinado propuesto | Validación |
|---|---|---|---|---|
| Rol y restricciones | Actúa como auditor y clasifica eventos sin autorización | Falso positivo por fuentes caídas | Clasifica usando cobertura, excepción y evidencia; abstente si faltan; cita fuente | Casos RF-03/04/07 |
| Few-shot | Extrae finalidad | Confunde registro CRM con envío | Ejemplos: registro sin envío→evento no probado; envío fechado→evento, con referencia. Devuelve JSON o desconocido | RF-02/05 |
| Razonamiento profundo | Evalúa revocación | Confusión de fechas y obligaciones | Usa intervalos UTC [inicio,fin), distingue revocación efectiva y pendiente; entrega tabla de decisión y evidencias | RF-06 |

Pendiente: ejecutar prompts refinados, guardar respuestas literales y comparación esperado/observado con aprobación del equipo. No presentar propuestas como experimentos realizados. Skills reutilizables: skills/impacto-ddd y skills/auditar-rtm; herramientas Python locales. Evidencia de validación estructural en evidencia/.
