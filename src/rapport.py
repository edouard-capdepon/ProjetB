#!/usr/bin/env python3
"""Le rapport quotidien : ce qui s'est passé chez les petites valeurs.

Deux sections, deux natures de signal. Les dépôts réglementaires disent ce
que les sociétés déclarent ; les mouvements de cours disent ce que le
marché en fait. Les secondes n'ont pas besoin des premières, et
réciproquement — d'où la séparation.

Le périmètre est posé avant toute sélection, jamais après : une société
hors de la fourchette de capitalisation ou sous le seuil de liquidité ne
figure dans aucune des deux sections, quelle que soit son actualité. Un
titre qu'on ne peut pas acheter n'est pas une occasion.

Usage : rapport.py [jours] [--html chemin]
"""
from __future__ import annotations

import os
import pathlib
import sys
from datetime import date

from commun import connexion, tolere_tuyau_ferme
from regles import est_routine, priorite, titre_creux

# Adresse publique, pour les liens des courriels. Vide = pas de lien.
URL_PUBLIQUE = os.environ.get("SMALLCAPS_URL", "https://projetb.fauneaudin.com")

# --- Périmètre. Ces quatre nombres définissent le produit. ---
CAP_MAX = 500_000_000      # au-delà, ce n'est plus une petite valeur
CAP_MIN = 2_000_000        # en deçà, coquille vide : le flottant ne cote plus vraiment
ECHANGE_MIN = 10_000       # euros échangés par jour, moyenne 20 séances
# --- Seuils d'anomalie de marché ---
VARIATION = 0.08           # 8 % sur une séance
VOLUME_X = 3.0             # trois fois le volume moyen

ETIQUETTES = {
    "alerte": "ALERTE", "controle": "CONTRÔLE", "capital": "CAPITAL",
    "seuil": "SEUIL", "direction": "DIRECTION", "resultats": "RÉSULTATS",
    "croissance": "ACTIVITÉ", "autre": "—",
}

PERIMETRE = """
SELECT DISTINCT ON (isin)
       isin, seance, cloture, capitalisation, echange_moyen_20s
FROM valorisation
WHERE capitalisation IS NOT NULL
ORDER BY isin, seance DESC
"""

DEPOTS = f"""
WITH perimetre AS ({PERIMETRE}),
retenus AS (
    SELECT p.isin, p.capitalisation, p.echange_moyen_20s
    FROM perimetre p
    JOIN societe s USING (isin)
    WHERE s.actif
      AND NOT coalesce(s.cac40, false)
      AND p.capitalisation BETWEEN %(cap_min)s AND %(cap_max)s
      AND p.echange_moyen_20s >= %(echange_min)s
),
fenetre AS (
    SELECT d.titre, d.titre_extrait, d.sous_type, d.langue, d.url_document, d.date_amf,
           s.nom, s.mnemonique, r.capitalisation, r.echange_moyen_20s,
           bool_or(d.langue = 'Français') OVER (
               PARTITION BY d.isin, d.date_amf::date, d.code_stp) AS a_version_fr
    FROM depot d
    JOIN societe s USING (isin)
    JOIN retenus r ON r.isin = d.isin
    WHERE d.date_amf >= current_date - %(jours)s::int
)
SELECT titre, titre_extrait, sous_type, url_document, date_amf, nom, mnemonique,
       capitalisation, echange_moyen_20s
FROM fenetre
WHERE langue = 'Français' OR NOT a_version_fr
ORDER BY date_amf DESC
"""

MOUVEMENTS = f"""
WITH perimetre AS ({PERIMETRE}),
retenus AS (
    SELECT p.isin, p.capitalisation, p.echange_moyen_20s
    FROM perimetre p
    JOIN societe s USING (isin)
    WHERE s.actif AND NOT coalesce(s.cac40, false)
      AND p.capitalisation BETWEEN %(cap_min)s AND %(cap_max)s
      AND p.echange_moyen_20s >= %(echange_min)s
),
serie AS (
    SELECT c.isin, c.seance, c.cloture, c.volume,
           lag(c.cloture) OVER (PARTITION BY c.isin ORDER BY c.seance) AS veille,
           avg(c.volume) OVER (PARTITION BY c.isin ORDER BY c.seance
                               ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING) AS volume_moyen
    FROM cours c
    JOIN retenus USING (isin)
),
derniere AS (SELECT max(seance) AS seance FROM cours),
anomalies AS (
    SELECT s.nom, s.mnemonique, e.isin, e.seance, e.cloture, e.veille,
           e.volume, e.volume_moyen, r.capitalisation,
           row_number() OVER (PARTITION BY e.isin
                              ORDER BY abs(e.cloture / e.veille - 1) DESC) AS rang
    FROM serie e
    JOIN societe s USING (isin)
    JOIN retenus r USING (isin)
    WHERE e.seance >= (SELECT seance FROM derniere) - %(jours)s::int
      AND e.veille IS NOT NULL AND e.veille > 0
      AND (abs(e.cloture / e.veille - 1) >= %(variation)s
           OR (e.volume_moyen > 0 AND e.volume >= %(volume_x)s * e.volume_moyen))
)
SELECT nom, mnemonique, seance, cloture, veille, volume, volume_moyen, capitalisation
FROM anomalies
WHERE rang <= 2
ORDER BY abs(cloture / veille - 1) DESC
LIMIT 25
"""


def meur(valeur) -> str:
    return f"{valeur / 1e6:,.0f} M€".replace(",", " ") if valeur else "—"


def euros(valeur) -> str:
    return f"{valeur:,.0f} €".replace(",", " ") if valeur else "—"


def collecte(cx, jours: int):
    bornes = {"cap_min": CAP_MIN, "cap_max": CAP_MAX, "echange_min": ECHANGE_MIN,
              "jours": jours, "variation": VARIATION, "volume_x": VOLUME_X}

    evenements, ecartes = [], 0
    for titre, extrait, sous_type, url, quand, nom, mnemo, cap, echange in cx.execute(DEPOTS, bornes):
        if est_routine(titre, sous_type) or (extrait and est_routine(extrait, sous_type)):
            ecartes += 1
            continue
        if titre_creux(titre):
            # L'intitulé vient du PDF, pas de l'émetteur : on le signale.
            intitule = f"» {extrait}" if extrait else "(titre non renseigné — voir le document)"
            rang, etiquette = priorite(extrait or titre, sous_type)
        else:
            intitule = titre
            rang, etiquette = priorite(titre, sous_type)
        evenements.append((rang, etiquette, quand, nom, mnemo, intitule, url, cap, echange))
    evenements.sort(key=lambda e: (e[0], -e[2].timestamp()))

    mouvements = cx.execute(MOUVEMENTS, bornes).fetchall()
    univers = cx.execute(
        f"SELECT count(*) FROM ({PERIMETRE}) p JOIN societe s USING (isin) "
        "WHERE s.actif AND NOT coalesce(s.cac40, false) "
        "AND p.capitalisation BETWEEN %(cap_min)s AND %(cap_max)s "
        "AND p.echange_moyen_20s >= %(echange_min)s", bornes).fetchone()[0]
    return evenements, mouvements, ecartes, univers


def en_texte(evenements, mouvements, ecartes, univers, jours):
    out = [f"\nPetites valeurs françaises — {date.today():%d/%m/%Y}",
           f"Périmètre : {univers} sociétés de {meur(CAP_MIN)} à {meur(CAP_MAX)}, "
           f"échangeant au moins {euros(ECHANGE_MIN)} par jour", ""]

    out.append(f"ÉVÉNEMENTS ({len(evenements)} retenus, {ecartes} formalités écartées)")
    for rang, etiq, quand, nom, mnemo, titre, url, cap, echange in evenements:
        out.append(f"  [{ETIQUETTES[etiq]:<9}] {quand:%d/%m} {(nom or '')[:24]:<24} "
                   f"{meur(cap):>9}  {titre[:66]}")
    if not evenements:
        out.append("  Rien à signaler.")

    out.append(f"\nMOUVEMENTS DE COURS ({len(mouvements)})")
    for nom, mnemo, seance, cloture, veille, volume, vol_moyen, cap in mouvements:
        var = (float(cloture) / float(veille) - 1) * 100
        fois = float(volume) / float(vol_moyen) if vol_moyen else 0
        out.append(f"  {seance:%d/%m} {(nom or '')[:24]:<24} {meur(cap):>9} "
                   f"{var:+7.1f}%  volume x{fois:,.1f}")
    if not mouvements:
        out.append("  Aucun mouvement notable.")
    out.append("")
    return "\n".join(out)


def en_html(evenements, mouvements, ecartes, univers, jours):
    def lignes_evt():
        if not evenements:
            return '<tr><td colspan="4" style="padding:10px;color:#777">Rien à signaler.</td></tr>'
        html = []
        for rang, etiq, quand, nom, mnemo, titre, url, cap, echange in evenements:
            couleur = {1: "#b00020", 2: "#9a6700", 3: "#1a5d1a"}.get(rang, "#555")
            lien = f'<a href="{url}" style="color:#1a4480;text-decoration:none">{titre}</a>' if url else titre
            html.append(
                f'<tr style="border-top:1px solid #eee">'
                f'<td style="padding:7px 9px;white-space:nowrap;color:{couleur};'
                f'font-weight:600;font-size:12px">{ETIQUETTES[etiq]}</td>'
                f'<td style="padding:7px 9px;white-space:nowrap;color:#666;font-size:12px">{quand:%d/%m}</td>'
                f'<td style="padding:7px 9px;white-space:nowrap"><b>{nom or ""}</b>'
                f'<br><span style="color:#888;font-size:11px">{mnemo or ""} · {meur(cap)}</span></td>'
                f'<td style="padding:7px 9px">{lien}</td></tr>')
        return "".join(html)

    def lignes_mvt():
        if not mouvements:
            return '<tr><td colspan="4" style="padding:10px;color:#777">Aucun mouvement notable.</td></tr>'
        html = []
        for nom, mnemo, seance, cloture, veille, volume, vol_moyen, cap in mouvements:
            var = (float(cloture) / float(veille) - 1) * 100
            fois = float(volume) / float(vol_moyen) if vol_moyen else 0
            couleur = "#b00020" if var < 0 else "#1a5d1a"
            html.append(
                f'<tr style="border-top:1px solid #eee">'
                f'<td style="padding:7px 9px;color:#666;font-size:12px">{seance:%d/%m}</td>'
                f'<td style="padding:7px 9px"><b>{nom or ""}</b>'
                f'<span style="color:#888;font-size:11px"> · {meur(cap)}</span></td>'
                f'<td style="padding:7px 9px;text-align:right;color:{couleur};'
                f'font-weight:600">{var:+.1f}&nbsp;%</td>'
                f'<td style="padding:7px 9px;text-align:right;color:#666">volume ×{fois:,.1f}</td></tr>')
        return "".join(html)

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<title>Petites valeurs — {date.today():%d/%m/%Y}</title></head>
<body style="margin:0;padding:22px;background:#f6f6f4;
             font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1a1a1a">
<div style="max-width:860px;margin:0 auto;background:#fff;border:1px solid #e3e3e0;padding:26px">
  <h1 style="margin:0 0 4px;font-size:19px">Petites valeurs françaises</h1>
  <p style="margin:0 0 20px;color:#777;font-size:12px">
    {date.today():%A %d %B %Y} · {jours} jour(s) · {univers} sociétés suivies,
    de {meur(CAP_MIN)} à {meur(CAP_MAX)}, échangeant au moins {euros(ECHANGE_MIN)} par jour
  </p>

  <h2 style="font-size:14px;margin:0 0 6px;padding-bottom:5px;border-bottom:2px solid #1a1a1a">
    Événements <span style="font-weight:400;color:#888">— {len(evenements)} retenus,
    {ecartes} formalités écartées</span></h2>
  <table style="width:100%;border-collapse:collapse;font-size:13px">{lignes_evt()}</table>

  <h2 style="font-size:14px;margin:26px 0 6px;padding-bottom:5px;border-bottom:2px solid #1a1a1a">
    Mouvements de cours <span style="font-weight:400;color:#888">— variation ≥
    {VARIATION:.0%} ou volume ≥ ×{VOLUME_X:.0f}</span></h2>
  <table style="width:100%;border-collapse:collapse;font-size:13px">{lignes_mvt()}</table>

  {f'<p style="margin-top:22px;font-size:12px"><a href="{URL_PUBLIQUE}/" style="color:#1a4480;text-decoration:none">Voir en ligne</a> &nbsp;·&nbsp; <a href="{URL_PUBLIQUE}/semaine" style="color:#1a4480;text-decoration:none">la semaine</a> &nbsp;·&nbsp; <a href="{URL_PUBLIQUE}/archives/{date.today():%Y-%m-%d}.html" style="color:#1a4480;text-decoration:none">archive du jour</a></p>' if URL_PUBLIQUE else ''}
  <p style="margin-top:26px;padding-top:12px;border-top:1px solid #eee;
            color:#888;font-size:11px;line-height:1.6">
    Sources : information réglementée transmise par l'AMF via info-financiere.gouv.fr ;
    cours et volumes via yfinance. Les capitalisations reposent sur un nombre d'actions
    rafraîchi au plus toutes les quatre semaines.<br>
    Ce document est un relevé de faits publics. Il ne constitue pas une recommandation
    d'investissement et son auteur n'est pas conseiller en investissement financier.
  </p>
</div></body></html>"""


def main() -> int:
    tolere_tuyau_ferme()
    jours = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1
    cx = connexion()
    donnees = collecte(cx, jours)
    print(en_texte(*donnees, jours))

    if "--html" in sys.argv:
        chemin = pathlib.Path(sys.argv[sys.argv.index("--html") + 1])
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(en_html(*donnees, jours), encoding="utf-8")
        taille = chemin.stat().st_size // 1024
        print(f"HTML écrit : {chemin} ({taille} Kio)")
        if taille > 90:
            print("  ATTENTION : au-delà d'une centaine de kilo-octets, Gmail "
                  "tronque le message. Réduire la fenêtre ou scinder l'envoi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
