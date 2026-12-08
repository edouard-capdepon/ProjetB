#!/usr/bin/env python3
"""Ce qui mérite d'être lu, sur une fenêtre donnée.

Trois étapes, chacune mesurée : appariement des versions française et
anglaise, mise à l'écart des formalités périodiques, puis classement par
priorité. Le décompte de chaque étape est affiché — sans lui on ne sait
pas si un rapport vide signifie « rien ne s'est passé » ou « le filtre
est trop serré ».

Usage : selection.py [jours]        (défaut : 1)
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import date, timedelta

from commun import connexion, tolere_tuyau_ferme
from regles import est_routine, priorite, titre_creux

# Les deux versions linguistiques d'un même dépôt partagent la société,
# la journée et le code de sous-type. On garde le français quand il existe.
REQUETE = """
WITH fenetre AS (
    SELECT d.uin, d.titre, d.sous_type, d.langue, d.url_document, d.date_amf,
           s.nom, s.mnemonique, s.cac40,
           bool_or(d.langue = 'Français') OVER (
               PARTITION BY d.isin, d.date_amf::date, d.code_stp
           ) AS a_version_fr
    FROM depot d
    JOIN societe s USING (isin)
    WHERE d.date_amf >= %s AND d.date_amf < %s
)
SELECT uin, titre, sous_type, langue, url_document, date_amf, nom, mnemonique, cac40,
       (langue = 'Français' OR NOT a_version_fr) AS retenu_langue
FROM fenetre
ORDER BY date_amf DESC
"""

ETIQUETTES = {
    "alerte": "ALERTE", "controle": "CONTRÔLE", "capital": "CAPITAL",
    "seuil": "SEUIL", "direction": "DIRECTION", "resultats": "RÉSULTATS",
    "croissance": "ACTIVITÉ", "autre": "—",
}


def main() -> int:
    tolere_tuyau_ferme()
    jours = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    fin = date.today() + timedelta(days=1)
    debut = fin - timedelta(days=jours + 1)

    cx = connexion()
    lignes = cx.execute(REQUETE, (debut, fin)).fetchall()

    total = len(lignes)
    apres_langue = [l for l in lignes if l[9]]
    retenus, ecartes = [], Counter()

    for uin, titre, sous_type, langue, url, quand, nom, mnemo, cac40, _ in apres_langue:
        motif = est_routine(titre, sous_type)
        if motif:
            ecartes[motif] += 1
            continue
        rang, etiquette = priorite(titre, sous_type)
        retenus.append((rang, etiquette, quand, nom, mnemo, titre, url, cac40))

    retenus.sort(key=lambda r: (r[0], r[2]), reverse=False)

    print(f"\nFenêtre : {jours} jour(s) jusqu'à aujourd'hui")
    print(f"  dépôts bruts            {total:>5}")
    print(f"  après appariement FR/EN {len(apres_langue):>5}"
          f"   (-{total - len(apres_langue)})")
    print(f"  après retrait formalités{sum(ecartes.values()):>5} écartés"
          f"   -> {len(retenus)} à lire")
    for motif, n in ecartes.most_common():
        print(f"      {motif:<18} {n:>4}")
    print()

    # Les franchissements de seuil n'ont pas de titre exploitable — « qui »,
    # « combien » et « dans quel sens » sont dans le PDF. Les lister un par un
    # noie le reste sans rien apprendre : on les regroupe en une ligne.
    seuils = [r for r in retenus if r[1] == "seuil" and titre_creux(r[5])]
    autres = [r for r in retenus if r not in seuils]

    for rang, etiquette, quand, nom, mnemo, titre, url, cac40 in autres:
        marque = "·" if cac40 else " "
        intitule = "(titre non renseigné — voir le document)" if titre_creux(titre) else (titre or "")
        print(f"{marque}[{ETIQUETTES[etiquette]:<9}] {quand:%d/%m %H:%M} "
              f"{(nom or '')[:26]:<26} {intitule[:78]}")

    if seuils:
        societes = sorted({(s[3] or "?") for s in seuils})
        apercu = ", ".join(societes[:10])
        reste = f" et {len(societes) - 10} autres" if len(societes) > 10 else ""
        print(f"\n [SEUIL    ] {len(seuils)} franchissements, {len(societes)} sociétés : "
              f"{apercu}{reste}")
        print("             (sens et quotité non publiés dans les métadonnées — "
              "lecture du document requise)")

    if not retenus:
        print("  Rien à signaler sur la période.")
    print(f"\n· = membre du CAC 40\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
