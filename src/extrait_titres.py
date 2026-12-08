#!/usr/bin/env python3
"""Récupère l'intitulé des communiqués dont le titre déclaré est vide.

Environ un émetteur sur trois recopie le nom de la catégorie à la place
du titre. Le communiqué est alors dans le PDF, dont l'API donne l'adresse.
Le volume est faible — deux à trois par jour dans le périmètre — donc une
extraction page par page suffit.

Ce qu'on en tire est rangé dans une colonne distincte du titre déclaré :
on doit toujours pouvoir dire si une ligne du rapport vient de l'émetteur
ou d'une heuristique.

Usage : extrait_titres.py [jours]
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from commun import connexion, session_http, tolere_tuyau_ferme
from regles import titre_creux

TIMEOUT = 25
LONGUEUR_MIN = 30      # en deçà, c'est un en-tête, pas un titre
LONGUEUR_MAX = 180

# Le décor des communiqués : mention légale, date, ville, en-tête. Relevé
# sur les quinze premières extractions, qui en étaient pleines. Les motifs
# valent en début de ligne, pas seuls sur la ligne : « Paris, le 7 décembre
# 2026 » et « Société anonyme au capital de 1 611 465,60 euros » étaient
# passés parce qu'ils sont suivis de quelque chose.
BRUIT = re.compile(
    r"^("
    r"communiqu. (de presse|financier)|press release|"
    r"information (financi.re )?r.glement.e|regulated information|"
    r"soci.t. (anonyme|par actions|europ.enne)|"
    r"(au )?capital (social )?de \d|si.ge social|rcs\b|siret\b|num.ro de tva|"
    r"[A-Z][\w'-]{2,22},? le \d|"               # « Paris, le 7 décembre 2026 »
    r"le \d{1,2} [a-z]+ \d{4}|"
    r"\d{1,2}[ /.]\d{1,2}[ /.]\d{2,4}|"
    r"page \d|www\.|https?:|isin\b|mn.monique|euronext\b|"
    r"[\d\s.,:/€%-]+"
    r")", re.I)


def premier_titre(texte: str) -> str | None:
    """Le premier paragraphe qui ressemble à un intitulé."""
    for brute in texte.splitlines()[:40]:
        ligne = " ".join(brute.split())
        if not ligne or BRUIT.match(ligne):
            continue
        if LONGUEUR_MIN <= len(ligne) <= LONGUEUR_MAX:
            return ligne
    return None


def extrait(http, url: str) -> tuple[str | None, str]:
    try:
        reponse = http.get(url, timeout=TIMEOUT)
        reponse.raise_for_status()
    except Exception as err:
        return None, f"téléchargement : {type(err).__name__}"

    with tempfile.TemporaryDirectory() as bac:
        fichier = Path(bac) / "depot.pdf"
        fichier.write_bytes(reponse.content)
        try:
            sortie = subprocess.run(
                ["pdftotext", "-f", "1", "-l", "2", "-layout", str(fichier), "-"],
                capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            return None, "pdftotext absent (paquet poppler-utils)"
        except subprocess.TimeoutExpired:
            return None, "pdftotext : délai dépassé"
    if sortie.returncode != 0:
        return None, f"pdftotext : code {sortie.returncode}"

    trouve = premier_titre(sortie.stdout)
    return (trouve, "ok") if trouve else (None, "aucune ligne exploitable")


def main() -> int:
    tolere_tuyau_ferme()
    jours = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    cx = connexion()
    http = session_http()

    candidats = cx.execute(
        """SELECT uin, titre, url_document FROM depot
           WHERE date_amf >= current_date - %s::int
             AND url_document IS NOT NULL
             AND titre_extrait IS NULL
             AND extraction_le IS NULL
           ORDER BY date_amf DESC""",
        (jours,)).fetchall()

    a_traiter = [(uin, url) for uin, titre, url in candidats if titre_creux(titre)]
    print(f"{len(a_traiter)} communiqué(s) sans titre déclaré sur {len(candidats)} dépôts")

    obtenus = 0
    for uin, url in a_traiter:
        trouve, note = extrait(http, url)
        cx.execute(
            "UPDATE depot SET titre_extrait = %s, extraction_le = now(), extraction_note = %s "
            "WHERE uin = %s", (trouve, note, uin))
        if trouve:
            obtenus += 1
            print(f"  ✓ {trouve[:92]}")
        else:
            print(f"  · {note}")
    cx.commit()
    print(f"\n{obtenus}/{len(a_traiter)} intitulés récupérés")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
