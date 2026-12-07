CREATE TABLE eventos_ejecucion (
    org_id text NOT NULL,
    auditoria_id text NOT NULL,
    evento_id uuid NOT NULL DEFAULT gen_random_uuid(),
    fecha_hora timestamptz NOT NULL DEFAULT clock_timestamp(),
    etapa text NOT NULL CHECK (etapa IN ('P1', 'P2', 'P3')),
    tipo_evento text NOT NULL,
    estado text NOT NULL,
    origen text NOT NULL CHECK (origen IN ('BACKEND', 'AGENTE')),
    ejecucion_id uuid NOT NULL,
    secuencia bigint NOT NULL CHECK (secuencia > 0),
    hecho text NOT NULL,
    codigo_motivo text,
    referencia_interna jsonb,
    detalles jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (org_id, auditoria_id, secuencia),
    UNIQUE (evento_id),
    UNIQUE (org_id, auditoria_id, ejecucion_id, tipo_evento, origen, hecho)
);
