ALTER TABLE evaluaciones_auditoria
    DROP CONSTRAINT evaluaciones_auditoria_org_id_auditoria_id_fkey,
    ADD CONSTRAINT evaluaciones_auditoria_org_id_auditoria_id_fkey
        FOREIGN KEY (org_id, auditoria_id) REFERENCES auditorias (org_id, auditoria_id);

ALTER TABLE reproducciones_auditoria
    DROP CONSTRAINT reproducciones_auditoria_org_id_auditoria_id_fkey,
    ADD CONSTRAINT reproducciones_auditoria_org_id_auditoria_id_fkey
        FOREIGN KEY (org_id, auditoria_id) REFERENCES auditorias (org_id, auditoria_id);

ALTER TABLE coberturas
    ADD COLUMN evidencias_eliminadas_en timestamptz;

ALTER TABLE revisiones_hallazgo
    ADD COLUMN evidencias_expiradas boolean NOT NULL DEFAULT false;
