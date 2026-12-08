-- Certains émetteurs ne remplissent pas le titre : ils recopient le nom de
-- la catégorie. Le communiqué lui-même est dans le PDF. On stocke ce qu'on
-- en extrait à part du titre déclaré, pour qu'on sache toujours lequel on
-- lit — et on retient les échecs plutôt que de réessayer sans fin.

ALTER TABLE depot ADD COLUMN IF NOT EXISTS titre_extrait   text;
ALTER TABLE depot ADD COLUMN IF NOT EXISTS extraction_le   timestamptz;
ALTER TABLE depot ADD COLUMN IF NOT EXISTS extraction_note text;
