"""Règles de sélection des dépôts.

Ces règles sont du code versionné, pas du texte généré : on peut lire
pourquoi un communiqué a été retenu ou écarté, et `git log` dit depuis
quand. Rien ici n'est une appréciation financière — seulement un tri
entre ce qui mérite lecture et ce qui est une formalité périodique.
"""
from __future__ import annotations

import re
import unicodedata

# Formalités récurrentes. Déposées tantôt sous leur vrai sous-type, tantôt
# sous « Informations privilégiées » : c'est le titre qui tranche, pas la
# case cochée par l'émetteur.
ROUTINE = [
    # « Composition du capital au 30 novembre » est la même formalité que
    # « nombre total d'actions et de droits de vote », sous un autre nom.
    ("droits_de_vote", r"(nombre (total )?d.actions|droits? de vote|voting rights|number of shares|total number of|composition du capital)"),
    # Les rachats d'actions propres déclenchaient le motif « croissance »
    # sur les mots acquisition et cession. Ce sont des formalités.
    ("actions_propres", r"(actions? propres|treasury shares|actions? de l..?metteur|rachats? (d.actions|de titres)|share (buy-?back|repurchase))"),
    ("conference",     r"(midcap event|investor day|roadshow|conf.rence investisseurs|j\.?p\.? morgan (health|week))"),
    ("info_mensuelle", r"(information mensuelle|monthly information|monthly disclosure)"),
    ("liquidite",      r"(contrat de liquidit|liquidity (contract|agreement))"),
    ("rachat_suivi",   r"(d.clarations?[ _](hebdomadaire|mensuelle)|weekly (report|disclosure)|bilan semestriel|publication mensuelle)"),
    ("agenda",         r"(agenda financier|financial calendar|calendrier financier)"),
    ("lettre_mens",    r"(lettre mensuelle|monthly (newsletter|letter))"),
    ("doc_ag",         r"(documents? pr.paratoires|mise . disposition.*assembl|availability of.*(meeting|documents))"),
]

# Ce qui mérite d'arriver en tête. L'ordre compte : première règle qui mord.
PRIORITES = [
    # « Report de la publication » : une société qui repousse ses chiffres a
    # rarement une bonne raison. Observé sur Plesio, classé « autre » par la
    # première version des règles.
    (1, "alerte",      r"(avertissement sur r.sultat|profit warning|r.vision .* la baisse|abaisse ses (objectifs|pr.visions)|proc.dure de (sauvegarde|conciliation)|redressement judiciaire|liquidation judiciaire|report (de )?(la )?publication|suspension de (la )?cotation|d.faut de paiement|continuit. d.exploitation|refus de certifier|r.serves? des commissaires)"),
    (1, "controle",    r"(offre publique|opa |ope |prise de contr.le|changement de contr.le|takeover)"),
    (2, "capital",     r"(augmentation de capital|capital increase|.mission d.obligations|financement|dilution|placement priv|structure financi.re|renforcement des fonds propres|obligations convertibles|oceane|attribution de bsa|regroupement d.actions|r.duction de capital)"),
    (2, "seuil",       r"(franchissement de seuil|threshold)"),
    (2, "direction",   r"(nomination|d.mission|d.part du|changement de direction|nouveau directeur g.n.ral|ceo)"),
    # Les émetteurs écrivent « Résultats S1 2026 » ou « Activité du T3 »,
    # pas « résultats semestriels ». Vocabulaire relevé sur les titres réels.
    (3, "resultats",   r"(r.sultats\b|activit. (du |annuelle|semestrielle|trimestrielle)|\bs[12] 20\d\d|\bt[1-4] 20\d\d|premier semestre|second semestre|chiffre d.affaires|trimestre|revenue|full.year results|half.year results)"),
    (3, "croissance",  r"(contrat|commande|partenariat|s.associe|team up|join forces|acquisition|cession|agreement|partnership|contract award|remporte|signe un|.tend son|.largit|s.impose|s.lectionn|retenu par|lance (son|sa|un|une)|co.entreprise|joint.venture|acc.l.re|lancement commercial|mise sur le march.|autorisation de mise sur le march.|obtient|brevet)"),
]

# Titre qui ne fait que recopier la catégorie : inexploitable tel quel.
TITRE_CREUX = r"^(informations? privil.gi.es?( / .*)?|autres communiqu.s|communiqu.|franchissements? de seuils?( et d.claration d.intention)?)$"


def _nu(texte: str | None) -> str:
    """Minuscules, sans accents : les titres arrivent en capitales, en
    minuscules, accentués ou non, selon l'émetteur."""
    if not texte:
        return ""
    plat = unicodedata.normalize("NFD", texte)
    return "".join(c for c in plat if unicodedata.category(c) != "Mn").lower().strip()


def est_routine(titre: str | None, sous_type: str | None) -> str | None:
    """Renvoie le motif de mise à l'écart, ou None si le dépôt est à lire."""
    cible = _nu(titre) or _nu(sous_type)
    for motif, patron in ROUTINE:
        if re.search(patron, cible):
            return motif
    return None


def titre_creux(titre: str | None) -> bool:
    return bool(re.match(TITRE_CREUX, _nu(titre)))


def priorite(titre: str | None, sous_type: str | None) -> tuple[int, str]:
    """(rang, étiquette). Rang 1 = à lire d'abord, 4 = sans étiquette."""
    cible = f"{_nu(titre)} {_nu(sous_type)}"
    for rang, etiquette, patron in PRIORITES:
        if re.search(patron, cible):
            return rang, etiquette
    return 4, "autre"
