CREATE TABLE reproducciones_auditoria (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    reproduccion_id uuid PRIMARY KEY,
    comparacion jsonb NOT NULL,
    FOREIGN KEY (org_id, auditoria_id) REFERENCES snapshots_auditoria (org_id, auditoria_id)
);
