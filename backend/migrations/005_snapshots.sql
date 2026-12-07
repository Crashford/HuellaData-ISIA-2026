CREATE TABLE snapshots_auditoria (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    snapshot_id uuid NOT NULL DEFAULT gen_random_uuid(),
    esquema_version integer NOT NULL,
    contenido jsonb NOT NULL,
    digest text NOT NULL CHECK (length(digest) = 64),
    sellado_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    expira_en timestamptz,
    PRIMARY KEY (org_id, auditoria_id),
    UNIQUE (snapshot_id),
    FOREIGN KEY (org_id, auditoria_id) REFERENCES auditorias (org_id, auditoria_id)
);

CREATE TABLE evaluaciones_auditoria (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    evaluacion_id uuid NOT NULL DEFAULT gen_random_uuid(),
    evento_id text NOT NULL,
    id_rn text NOT NULL,
    version_regla text,
    estado text NOT NULL CHECK (estado IN ('SIN_HALLAZGO', 'POSIBLE_INCONSISTENCIA', 'INDETERMINADO', 'EXCEPCION_VERIFICADA')),
    motivo text NOT NULL,
    evidencia_ids text[] NOT NULL,
    cobertura_ids text[] NOT NULL,
    conflicto jsonb NOT NULL,
    riesgo_preliminar text,
    PRIMARY KEY (org_id, auditoria_id, evento_id, id_rn),
    UNIQUE (evaluacion_id),
    FOREIGN KEY (org_id, auditoria_id) REFERENCES snapshots_auditoria (org_id, auditoria_id)
);
