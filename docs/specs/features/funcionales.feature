Feature: Requisitos funcionales HuellaData

  @RF-01
  Scenario: Identidad ambigua
    Given dos titulares candidatos para un evento
    When se ejecuta la correlación
    Then el evento queda indeterminado sin fusionar titulares

  @RF-02
  Scenario: Autorización sin fecha legible
    Given un documento con fecha ilegible
    When GenAI extrae sus campos
    Then la fecha queda desconocida con referencia documental y no se inventa

  @RF-03
  Scenario: Fuente incompleta
    Given un CRM no responde en una consulta paginada
    When el agente termina sus reintentos
    Then se registra cobertura incompleta y no se inventan eventos

  @RF-04
  Scenario: Excepción pendiente
    Given una excepción sin aprobación del responsable
    When se evalúa un evento sin autorización
    Then el resultado es INDETERMINADO

  @RF-05
  Scenario: Publicidad sin autorización
    Given un envío CRM evidenciado con autorización exclusiva de facturación, cobertura completa y sin excepción aplicable
    When se evalúa el evento
    Then se genera POSIBLE_INCONSISTENCIA con evidencias de ambas fuentes

  @RF-06
  Scenario: Evento posterior a revocación
    Given una autorización de publicidad revocada efectivamente a las 12:00 UTC y sin excepción aplicable, con cobertura completa
    When se evalúa un envío a las 12:00 UTC
    Then se genera POSIBLE_INCONSISTENCIA por revocación

  @RF-07
  Scenario: Cobertura insuficiente
    Given un evento con repositorio documental no disponible
    When se evalúa la autorización
    Then el resultado es INDETERMINADO y no conforme

  @RF-08
  Scenario: Sin fuente normativa
    Given una consulta sin fragmento normativo pertinente
    When se genera recomendación
    Then se indica soporte insuficiente sin cita inventada

  @RF-09
  Scenario: Reintento de solicitud
    Given una solicitud aceptada con clave idempotente y hash H
    When se repite la misma clave y hash
    Then se retorna la misma ejecución sin duplicar resultados

  @RF-10
  Scenario: Cierre humano
    Given un hallazgo pendiente y un auditor de la organización
    When el auditor lo cierra con motivo documentado
    Then se conserva decisión, actor e instante sin escribir en origen

  @RF-11
  Scenario: Reproducción
    Given una auditoría con snapshot íntegro y versión de reglas disponible
    When se reejecuta el motor determinista sin LLM
    Then se obtienen los mismos estados y referencias de evidencia

  @RF-12
  Scenario: Aislamiento
    Given un usuario de organización A y un hallazgo de B
    When solicita el hallazgo por API
    Then se retorna 404 sin revelar información de B
