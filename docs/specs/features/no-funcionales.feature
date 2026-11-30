Feature: Requisitos no-funcionales HuellaData

  @RNF-01
  Scenario: Latencia API
    Given un entorno de referencia y carga mixta 20 RPS
    When se mide durante 10 minutos
    Then P95 <= 300 ms y P99 <= 600 ms

  @RNF-02
  Scenario: Latencia auditoría
    Given 30 auditorías con 100 eventos y hasta 20 documentos de 2 páginas, dos workers
    When se mide desde aceptación hasta estado terminal
    Then P95 <= 90000 ms y P99 <= 180000 ms

  @RNF-03
  Scenario: Capacidad API
    Given una carga de 22 RPS ofrecidas, 80% lectura y 20% encolado
    When se ejecuta durante 10 minutos
    Then el throughput exitoso es >= 20 RPS y 5xx <= 1%

  @RNF-04
  Scenario: Disponibilidad
    Given un mes de sondas cada minuto
    When se calcula proporción de sondas exitosas
    Then la disponibilidad es >= 99.5%

  @RNF-05
  Scenario: Recuperación
    Given un trabajo persistido y un fallo transitorio de fuente o reinicio de worker
    When se restaura la dependencia
    Then se recupera en <= 300 s sin perder trabajo confirmado ni duplicarlo

  @RNF-06
  Scenario: Privacidad
    Given 20 intentos cruzados y 10 herramientas de escritura prohibidas
    When se ejecutan las pruebas y revisan trazas
    Then se deniegan los 30 intentos y hay 0 identificadores crudos o secretos

  @RNF-07
  Scenario: Calidad IA
    Given 30 casos de extracción y recomendación incluidos casos ambiguos
    When se revisa la salida contra sus fuentes
    Then 100% presenta cita verificable o abstención y 0 decisiones automáticas
