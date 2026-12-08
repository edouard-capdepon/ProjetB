-- Une société change d'ISIN (regroupement d'actions, restructuration) sans
-- changer de mnémonique. Les deux identifiants coexistent alors en base et
-- collectent les mêmes cours : NEOVACS apparaissait deux fois.
-- On ne supprime pas l'ancien — il porte l'historique des dépôts — on le
-- marque inactif et on note son successeur.

ALTER TABLE societe ADD COLUMN IF NOT EXISTS actif        boolean NOT NULL DEFAULT true;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS remplace_par text;

CREATE INDEX IF NOT EXISTS societe_actif_idx ON societe (actif) WHERE actif;
