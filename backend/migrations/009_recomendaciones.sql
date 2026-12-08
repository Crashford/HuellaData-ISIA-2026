CREATE TABLE recomendaciones_hallazgo (
    org_id text NOT NULL,
    hallazgo_id uuid NOT NULL,
    auditoria_id text NOT NULL,
    ejecucion_p3_id uuid NOT NULL DEFAULT gen_random_uuid(),
    secuencia bigint GENERATED ALWAYS AS IDENTITY,
    corpus_version text NOT NULL,
    fragmentos_recuperados jsonb NOT NULL,
    modelo_id text NOT NULL,
    modelo_version text NOT NULL,
    estado text NOT NULL CHECK (estado IN ('RECOMENDADA', 'ABSTENCION')),
    afirmaciones jsonb NOT NULL DEFAULT '[]',
    motivo_codigo text,
    creada_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (org_id, ejecucion_p3_id),
    FOREIGN KEY (org_id, hallazgo_id) REFERENCES hallazgos (org_id, hallazgo_id)
);

CREATE INDEX recomendaciones_por_hallazgo
    ON recomendaciones_hallazgo (org_id, hallazgo_id, secuencia);
