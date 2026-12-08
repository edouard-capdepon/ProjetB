#!/usr/bin/env python3
"""Collecte les dépôts d'information réglementée transmis par l'AMF.

Source : info-financiere.gouv.fr, mécanisme officiel français de stockage
centralisé (directive Transparence). API ouverte, sans clé, 10 000 appels
par IP et par jour.

Collecte incrémentale, jour par jour. Le découpage par journée évite le
plafond d'offset de l'API Explore (offset + limit <= 10 000) : le flux
produit environ 75 dépôts par jour, très en deçà.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta

from commun import API_AMF, PAGE, TIMEOUT, connexion, ferme_collecte, ouvre_collecte, session_http

SOURCE = "info-financiere"
RECUL_INITIAL = 30  # jours repris si la base est vide

CHAMPS = (
    "uin_idt_uin, uin_dat_amf, identificationsociete_iso_cd_isi,"
    " identificationsociete_iso_nom_soc,"
    " identificationsociete_iso_code_tkr_iso_cd_tkr,"
    " identificationsociete_iso_pay_ss, informationdeposee_inf_lng_inf,"
    " identificationdiffuseur_idi_cod_dif, type_d_information,"
    " sous_type_d_information, url_de_recuperation"
)


def depart(cx) -> date:
    """Reprend au lendemain du dernier dépôt connu, ou 30 jours en arrière."""
    ligne = cx.execute("SELECT max(date_amf)::date FROM depot").fetchone()
    if ligne and ligne[0]:
        return ligne[0]  # on refait la journée entière : les doublons sont filtrés
    return date.today() - timedelta(days=RECUL_INITIAL)


def page_du_jour(http, jour: date, offset: int) -> list[dict]:
    reponse = http.get(
        API_AMF,
        params={
            "select": CHAMPS,
            "where": f"uin_dat_amf >= date'{jour}' AND uin_dat_amf < date'{jour + timedelta(days=1)}'",
            "order_by": "uin_dat_amf asc",
            "limit": PAGE,
            "offset": offset,
        },
        timeout=TIMEOUT,
    )
    reponse.raise_for_status()
    return reponse.json().get("results", [])


def enregistre(cx, r: dict) -> bool:
    """Insère un dépôt. Renvoie False si on l'avait déjà."""
    isin = r.get("identificationsociete_iso_cd_isi")
    nom = r.get("identificationsociete_iso_nom_soc")
    vu = r.get("uin_dat_amf")

    if isin and nom:
        cx.execute(
            """INSERT INTO societe (isin, nom, mnemonique, pays, premier_vu, dernier_vu)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (isin) DO UPDATE
                 SET nom         = EXCLUDED.nom,
                     mnemonique  = COALESCE(EXCLUDED.mnemonique, societe.mnemonique),
                     dernier_vu  = GREATEST(societe.dernier_vu, EXCLUDED.dernier_vu)""",
            (isin, nom, r.get("identificationsociete_iso_code_tkr_iso_cd_tkr"),
             r.get("identificationsociete_iso_pay_ss"), vu, vu),
        )

    resultat = cx.execute(
        """INSERT INTO depot (uin, isin, nom_depose, date_amf, type_info,
                              sous_type, langue, diffuseur, url_document, source)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (uin) DO NOTHING""",
        (r.get("uin_idt_uin"), isin, nom, vu,
         r.get("type_d_information"), r.get("sous_type_d_information"),
         r.get("informationdeposee_inf_lng_inf"),
         r.get("identificationdiffuseur_idi_cod_dif"),
         r.get("url_de_recuperation"), SOURCE),
    )
    return resultat.rowcount == 1


def main() -> int:
    cx = connexion()
    http = session_http()
    ident = ouvre_collecte(cx, SOURCE)
    lus = inseres = 0

    try:
        jour = depart(cx)
        fin = date.today()
        while jour <= fin:
            offset = 0
            while True:
                lot = page_du_jour(http, jour, offset)
                if not lot:
                    break
                for enregistrement in lot:
                    lus += 1
                    if enregistre(cx, enregistrement):
                        inseres += 1
                cx.commit()
                if len(lot) < PAGE:
                    break
                offset += PAGE
            jour += timedelta(days=1)
    except Exception as err:
        cx.rollback()
        ferme_collecte(cx, ident, lus, inseres, f"{type(err).__name__}: {err}"[:500])
        print(f"ÉCHEC après {lus} lus : {err}", file=sys.stderr)
        return 1

    ferme_collecte(cx, ident, lus, inseres)
    print(f"{lus} dépôts lus, {inseres} nouveaux")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
