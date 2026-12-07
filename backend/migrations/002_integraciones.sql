CREATE TABLE coberturas (
    org_id text NOT NULL,
    cobertura_id uuid NOT NULL,
    auditoria_id text NOT NULL,
    fuente_id text NOT NULL,
    ambito text NOT NULL,
    desde timestamptz NOT NULL,
    hasta timestamptz NOT NULL CHECK (hasta > desde),
    estado text NOT NULL CHECK (estado IN ('COMPLETA', 'PARCIAL', 'NO_DISPONIBLE')),
    cursor_confirmado text,
    intentos integer NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    error_codigo text,
    items jsonb NOT NULL DEFAULT '[]'::jsonb,
    evidencia_expira_en timestamptz,
    PRIMARY KEY (org_id, cobertura_id),
    UNIQUE (org_id, auditoria_id, fuente_id, ambito, desde, hasta)
);
