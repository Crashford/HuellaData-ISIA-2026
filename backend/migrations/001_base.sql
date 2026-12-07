CREATE TABLE sesiones (
    token_digest bytea PRIMARY KEY CHECK (octet_length(token_digest) = 32),
    actor_id text NOT NULL CHECK (btrim(actor_id) <> ''),
    org_id text NOT NULL CHECK (btrim(org_id) <> ''),
    rol text NOT NULL CHECK (btrim(rol) <> ''),
    expira_en timestamptz NOT NULL,
    revocada_en timestamptz
);
