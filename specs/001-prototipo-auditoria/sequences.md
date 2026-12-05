# Diagramas de secuencia de P1, P2 y P3

## Solicitar y ejecutar una auditoría

```mermaid
sequenceDiagram
    actor A as Auditor
    participant API as API de auditoría
    participant DB as PostgreSQL
    participant W as Agente en worker BC-05
    participant F as Servidor MCP BC-03
    participant I as Identidad BC-01
    participant D as Autorizaciones BC-02
    participant C as Cumplimiento BC-04
    participant M as Motor determinista BC-05
    participant H as Hallazgos BC-06
    A->>API: POST auditorías con clave idempotente
    API->>API: Autorizar y normalizar petición
    API->>DB: Buscar clave por organización
    alt Clave existente con hash igual
        API-->>A: 202 con el mismo ID
    else Clave existente con hash distinto
        API-->>A: 409
    else Nueva solicitud
        API->>C: Resolver versiones inmutables
        API->>DB: Transacción con auditoría, clave, trabajo y outbox
        API-->>A: 202 tras confirmar
        W->>DB: Reclamar trabajo y generación
        W->>F: initialize y tools/list tras confirmar inicialización
        W->>F: tools/call listar_eventos sobre CRM
        W->>I: Resolver identidad por organización
        W->>F: tools/call consultar_historial por ámbito
        F-->>W: Páginas o errores MCP
        W->>DB: Registrar resultados MCP automáticamente
        W->>DB: Confirmar páginas, cursores y cobertura por ámbito
        alt Falla la consulta documental de C
            F-->>W: Error de fuente para C
            W->>DB: Persistir intento y esperar próximo turno de ejecución
            Note over W,DB: Al agotar intentos, conservar cobertura incompleta de C
            W->>DB: registrar_evento con referencia de cobertura de C
        end
        Note over W,DB: Tras reinicio, reclamar nueva generación y retomar avance confirmado
        W->>D: Obtener historia aplicable a cada instante
        W->>DB: Sellar snapshot y digest con versiones fijadas
        W->>M: Evaluar entradas selladas
        M-->>W: Resultados con estados, evidencia y cobertura
        W->>DB: Confirmar resultados, fin del trabajo y outbox
        Note over W,DB: Inicio, sellado y ejecución del motor quedan registrados automáticamente
        DB-->>H: Entrega por publicador de AuditoriaFinalizada
        H->>DB: Proyectar hallazgos con deduplicación
        A->>API: GET auditoría y hallazgos
        API-->>A: Estados y evidencias o proyección aún en curso
    end
```

## Revisar y cerrar un hallazgo

```mermaid
sequenceDiagram
    actor A as Auditor
    participant API as API de hallazgos
    participant H as Hallazgos BC-06
    participant B as Auditoría BC-05
    participant DB as PostgreSQL
    A->>API: GET hallazgos por auditoría
    API->>H: Consultar con ámbito autorizado
    H-->>API: Hallazgo, versión y referencias
    API-->>A: Datos para revisión
    A->>API: POST revisión CERRAR con motivo y evidencias
    API->>H: Orden con versión esperada, actor y organización
    H->>B: Validar que las referencias pertenecen al resultado
    alt Registro incompleto o evidencia inválida
        H-->>A: 422
    else Registro válido
        H->>DB: Cierre condicional más revisión y outbox en transacción
        alt Versión desactualizada o hallazgo cerrado
            DB-->>H: Conflicto
            H-->>A: 409
        else Cierre confirmado
            H-->>A: 201 con decisión, motivo, actor, fecha y evidencia
        end
    end
```

## Exportar y reproducir desde el snapshot

```mermaid
sequenceDiagram
    actor A as Auditor
    participant API as API de auditoría
    participant S as Snapshot y registro BC-05
    participant C as Versiones de BC-04
    participant M as Motor determinista BC-05
    A->>API: GET paquete de auditoría de P1
    API->>S: Autorizar ámbito y recuperar snapshot activo
    S-->>API: Paquete minimizado
    API-->>A: 200 con paquete
    A->>API: POST reproducciones con paquete
    API->>S: Cotejar identidad, digest, vigencia y resultado original
    alt Paquete alterado o expirado
        S-->>A: 422 o 410
    else Paquete íntegro
        API->>C: Resolver versiones congeladas y comprobar motor
        alt Versión no disponible
            C-->>A: 409 sin confirmación
        else Versiones disponibles
            API->>M: Ejecutar snapshot sin MCP, RAG ni GenAI
            M-->>API: Estados y referencias reproducidos
            API->>API: Comparar los tres casos de P1
            API-->>A: 200 con comparaciones e indicador de coincidencia
        end
    end
```

## Recuperar fragmentos y generar una recomendación para revisión

```mermaid
sequenceDiagram
    actor A as Auditor
    participant H as API y Hallazgos BC-06
    participant R as Recuperación RAG BC-04
    participant C as Índice de corpus versionado
    participant G as Modelo GenAI
    Note over A,H: Demo integrada con P2 completada y B abierto
    loop Corpus con política y corpus con glosario
        A->>H: POST recomendaciones para B con versión de corpus
        alt B está CERRADO
            H-->>A: 409 HALLAZGO_CERRADO sin invocaciones
        else B está PENDIENTE o EN_REVISION
            H->>R: Buscar con regla, finalidad y motivo
            R->>C: Consultar versión autorizada
            C-->>R: Fragmentos ordenados y metadatos de aplicabilidad
            R-->>H: Texto minimizado, versiones y localizadores
            H->>G: Invocar modelo con hallazgo y fragmentos
            G-->>H: Salida estructurada y referencia de inferencia
            H->>H: Cotejar pertenencia, literalidad y aplicabilidad
            alt B se cerró mientras se generaba
                H-->>A: 409 HALLAZGO_CERRADO
            else B sigue abierto y la acción tiene respaldo aplicable
                H-->>A: 201 RECOMENDADA con citas
            else B sigue abierto sin soporte o con cita inválida
                H-->>A: 201 ABSTENCION con motivo
            end
        end
    end
    A->>A: Examinar si el contenido citado respalda la acción
    A->>H: Registrar cierre humano de B
    H-->>A: 201 con revisión y nueva versión
    Note over A,H: El estado determinista de B permanece intacto
```

Los diagramas usan los [contratos HTTP](contracts/api.md) y los [eventos de dominio](contracts/events.md).
