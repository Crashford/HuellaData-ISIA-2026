CREATE TABLE corpus_versiones (
    org_id text NOT NULL,
    corpus_version text NOT NULL,
    corpus_id text NOT NULL,
    version text NOT NULL,
    publicado_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (org_id, corpus_version),
    UNIQUE (org_id, corpus_id, version)
);

CREATE TABLE corpus_fragmentos (
    org_id text NOT NULL,
    corpus_version text NOT NULL,
    documento_id text NOT NULL,
    version_documento text NOT NULL,
    fragmento_id text NOT NULL,
    localizador text NOT NULL,
    texto_minimizado text NOT NULL CHECK (length(btrim(texto_minimizado)) > 0),
    hash text NOT NULL,
    tipo text NOT NULL CHECK (tipo IN ('POLITICA', 'GLOSARIO')),
    aplicabilidad jsonb NOT NULL DEFAULT '[]',
    PRIMARY KEY (org_id, corpus_version, fragmento_id),
    FOREIGN KEY (org_id, corpus_version)
        REFERENCES corpus_versiones (org_id, corpus_version) ON DELETE CASCADE
);

INSERT INTO corpus_versiones (org_id, corpus_version, corpus_id, version)
VALUES
    ('ORG-SIM', 'CORPUS-SIM@1', 'CORPUS-SIM', '1'),
    ('ORG-SIM', 'CORPUS-SIM@2', 'CORPUS-SIM', '2')
ON CONFLICT DO NOTHING;

INSERT INTO corpus_fragmentos (
    org_id, corpus_version, documento_id, version_documento, fragmento_id,
    localizador, texto_minimizado, hash, tipo, aplicabilidad
)
VALUES
    (
        'ORG-SIM',
        'CORPUS-SIM@1',
        'POL-SIM-01',
        '1',
        'POL-SIM-01@1#publicidad',
        'publicidad',
        'Antes de decidir la acción correctiva por un envío publicitario, compruebe que exista una autorización vigente para publicidad.',
        '03acdee00b0d4659ea432bf76758e615d5582410da3dee56c8d71de62920aba4',
        'POLITICA',
        '[{"idRN": "RN-02", "finalidad": "PUBLICIDAD", "codigoAccion": "VERIFICAR_AUTORIZACION_PUBLICIDAD"}]'::jsonb
    ),
    (
        'ORG-SIM',
        'CORPUS-SIM@2',
        'GLO-SIM-01',
        '1',
        'GLO-SIM-01@1#publicidad',
        'publicidad',
        'Publicidad: comunicación cuyo propósito es promocionar productos o servicios.',
        'caa61cc0f666b6d30a074e3712943ca0274cdbd1e55252ec3b1fdc44f88f9b78',
        'GLOSARIO',
        '[]'::jsonb
    )
ON CONFLICT DO NOTHING;
