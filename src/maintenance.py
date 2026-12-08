#!/usr/bin/env python3
"""Entretien de la base, à lancer après chaque collecte.

Pour l'instant une seule tâche : repérer les sociétés qui partagent un
mnémonique. C'est la trace d'un changement d'ISIN. Le plus récemment vu
dans les dépôts réglementaires est le bon ; les autres sont désactivés
avec un renvoi vers lui, pas supprimés — ils portent l'historique.
"""
from __future__ import annotations

from commun import connexion, tolere_tuyau_ferme

DOUBLONS = """
WITH groupes AS (
    SELECT mnemonique,
           isin,
           nom,
           dernier_vu,
           row_number() OVER (PARTITION BY mnemonique ORDER BY dernier_vu DESC) AS rang,
           first_value(isin) OVER (PARTITION BY mnemonique ORDER BY dernier_vu DESC) AS courant
    FROM societe
    WHERE mnemonique IS NOT NULL
)
SELECT mnemonique, isin, nom, dernier_vu, rang, courant
FROM groupes
WHERE mnemonique IN (SELECT mnemonique FROM groupes GROUP BY mnemonique HAVING count(*) > 1)
ORDER BY mnemonique, rang
"""


def main() -> int:
    tolere_tuyau_ferme()
    cx = connexion()
    lignes = cx.execute(DOUBLONS).fetchall()

    if not lignes:
        print("Aucun mnémonique en double.")
        return 0

    desactives = 0
    for mnemonique, isin, nom, vu, rang, courant in lignes:
        etat = "CONSERVÉ" if rang == 1 else "désactivé"
        print(f"  {mnemonique:<8} {isin:<14} {etat:<10} vu le {vu:%d/%m/%Y}  {(nom or '')[:30]}")
        if rang > 1:
            cx.execute(
                "UPDATE societe SET actif = false, remplace_par = %s WHERE isin = %s",
                (courant, isin),
            )
            desactives += 1
    cx.commit()

    print(f"\n{desactives} société(s) désactivée(s), "
          f"{len({l[0] for l in lignes})} mnémonique(s) concerné(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
