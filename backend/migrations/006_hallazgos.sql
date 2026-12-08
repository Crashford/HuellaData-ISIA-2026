ALTER TABLE outbox_auditoria ADD COLUMN entregado_en timestamptz;

CREATE INDEX outbox_auditoria_pendiente ON outbox_auditoria (ocurrido_en, evento_id)
    WHERE tipo = 'AuditoriaFinalizada' AND entregado_en IS NULL;

CREATE TABLE hallazgos (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    hallazgo_id uuid NOT NULL DEFAULT gen_random_uuid(),
    evaluacion_id uuid NOT NULL UNIQUE REFERENCES evaluaciones_auditoria (evaluacion_id),
    estado text NOT NULL DEFAULT 'PENDIENTE' CHECK (estado IN ('PENDIENTE', 'EN_REVISION', 'CERRADO')),
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    PRIMARY KEY (org_id, hallazgo_id),
    FOREIGN KEY (org_id, auditoria_id) REFERENCES auditorias (org_id, auditoria_id)
);

CREATE INDEX hallazgos_auditoria ON hallazgos (org_id, auditoria_id, hallazgo_id);

CREATE TABLE revisiones_hallazgo (
    org_id text NOT NULL,
    hallazgo_id uuid NOT NULL,
    revision_id uuid NOT NULL DEFAULT gen_random_uuid(),
    version integer NOT NULL CHECK (version > 1),
    decision text NOT NULL CHECK (decision IN ('REVISAR', 'CERRAR')),
    motivo text NOT NULL CHECK (length(btrim(motivo)) > 0),
    actor_id text NOT NULL,
    instante timestamptz NOT NULL DEFAULT clock_timestamp(),
    evidencia_ids text[] NOT NULL CHECK (cardinality(evidencia_ids) > 0),
    riesgo_final text,
    accion_propuesta text,
    PRIMARY KEY (org_id, hallazgo_id, version),
    UNIQUE (revision_id),
    FOREIGN KEY (org_id, hallazgo_id) REFERENCES hallazgos (org_id, hallazgo_id)
);

CREATE UNIQUE INDEX revisiones_un_cierre ON revisiones_hallazgo (org_id, hallazgo_id)
    WHERE decision = 'CERRAR';

CREATE TABLE finalizaciones_procesadas (
    evento_id uuid PRIMARY KEY REFERENCES outbox_auditoria (evento_id)
);

CREATE TABLE outbox_hallazgos (
    evento_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id text NOT NULL,
    agregado_id uuid NOT NULL,
    tipo text NOT NULL DEFAULT 'HallazgoRevisado' CHECK (tipo = 'HallazgoRevisado'),
    esquema_version integer NOT NULL DEFAULT 1,
    version_agregado integer NOT NULL,
    ocurrido_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    correlacion_id text NOT NULL,
    payload jsonb NOT NULL,
    UNIQUE (org_id, agregado_id, version_agregado),
    FOREIGN KEY (org_id, agregado_id, version_agregado)
        REFERENCES revisiones_hallazgo (org_id, hallazgo_id, version)
);
