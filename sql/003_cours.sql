-- De quoi passer de l'ISIN au cours, et retenir les échecs plutôt que
-- de les réessayer indéfiniment.

ALTER TABLE societe ADD COLUMN IF NOT EXISTS ticker_yahoo   text;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS devise         text;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS nb_actions     bigint;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS nb_actions_le  timestamptz;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS echecs_yahoo   integer NOT NULL DEFAULT 0;
ALTER TABLE societe ADD COLUMN IF NOT EXISTS essai_yahoo_le timestamptz;

-- Capitalisation et liquidité, recalculées à la volée : le nombre d'actions
-- bouge lentement, les cours tous les jours. Stocker le produit figerait
-- l'un des deux.
CREATE OR REPLACE VIEW valorisation AS
SELECT s.isin,
       s.nom,
       s.mnemonique,
       s.cac40,
       c.seance,
       c.cloture,
       s.devise,
       s.nb_actions,
       (c.cloture * s.nb_actions)::bigint                        AS capitalisation,
       avg(c.cloture * c.volume) OVER (PARTITION BY s.isin
                                       ORDER BY c.seance
                                       ROWS BETWEEN 19 PRECEDING AND CURRENT ROW)
                                                                  AS echange_moyen_20s
FROM societe s
JOIN cours c USING (isin);
