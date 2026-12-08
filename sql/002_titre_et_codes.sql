-- Ajout des champs que la première lecture de l'API avait manqués.
-- Le titre est indispensable : sans lui, une information privilégiée
-- se résume à « telle société a publié quelque chose », ce qui n'informe pas.

ALTER TABLE depot    ADD COLUMN IF NOT EXISTS titre         text;
ALTER TABLE depot    ADD COLUMN IF NOT EXISTS date_emission timestamptz;
ALTER TABLE depot    ADD COLUMN IF NOT EXISTS code_stp      text;

ALTER TABLE societe  ADD COLUMN IF NOT EXISTS lei           text;
ALTER TABLE societe  ADD COLUMN IF NOT EXISTS site_web      text;
ALTER TABLE societe  ADD COLUMN IF NOT EXISTS cac40         boolean;

CREATE INDEX IF NOT EXISTS depot_code_stp_idx ON depot (code_stp);
