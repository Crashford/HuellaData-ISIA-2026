CREATE TABLE auditorias (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    solicitante_id text NOT NULL,
    desde timestamptz NOT NULL,
    hasta timestamptz NOT NULL CHECK (hasta > desde),
    fuentes text[] NOT NULL CHECK (cardinality(fuentes) > 0),
    clave_idempotencia text NOT NULL,
    hash_peticion text NOT NULL,
    estado text NOT NULL CHECK (estado IN ('PENDIENTE', 'EN_CURSO', 'COMPLETADA', 'COMPLETADA_PARCIAL', 'FALLIDA')),
    politicas jsonb NOT NULL,
    motor_version text NOT NULL,
    creada_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    terminada_en timestamptz,
    PRIMARY KEY (org_id, auditoria_id),
    UNIQUE (org_id, clave_idempotencia)
);

CREATE TABLE trabajos_auditoria (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    intento integer NOT NULL DEFAULT 0,
    generacion bigint NOT NULL DEFAULT 0,
    ejecucion_id uuid,
    disponible_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    lease_hasta timestamptz,
    PRIMARY KEY (org_id, auditoria_id),
    FOREIGN KEY (org_id, auditoria_id) REFERENCES auditorias (org_id, auditoria_id)
);

CREATE INDEX trabajos_auditoria_disponibles ON trabajos_auditoria (disponible_en);

CREATE TABLE outbox_auditoria (
    evento_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id text NOT NULL,
    agregado_id text NOT NULL,
    tipo text NOT NULL CHECK (tipo IN ('AuditoriaSolicitada', 'AuditoriaFinalizada')),
    esquema_version integer NOT NULL DEFAULT 1,
    version_agregado integer NOT NULL CHECK (version_agregado IN (1, 2)),
    ocurrido_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    correlacion_id text NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (org_id, agregado_id, version_agregado),
    FOREIGN KEY (org_id, agregado_id) REFERENCES auditorias (org_id, auditoria_id)
);

ALTER TABLE eventos_ejecucion ADD FOREIGN KEY (org_id, auditoria_id)
    REFERENCES auditorias (org_id, auditoria_id);
ALTER TABLE coberturas ADD COLUMN fallos_consecutivos integer NOT NULL DEFAULT 0
    CHECK (fallos_consecutivos >= 0);
