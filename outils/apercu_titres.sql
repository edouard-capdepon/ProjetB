-- Les titres bruts, sans filtre ni troncature.
-- Dans un fichier plutôt qu'en ligne : l'imbrication des guillemets entre
-- le shell du nœud, pct exec, su et psql est une source d'erreurs sans fin.
\pset format aligned
\pset border 1

SELECT left(nom_depose, 20)          AS societe,
       left(sous_type, 22)           AS sous_type,
       coalesce(titre, '(vraiment NULL)') AS titre_brut
FROM depot
WHERE date_amf >= current_date - 3
  AND langue = 'Français'
ORDER BY date_amf DESC
LIMIT 35;
