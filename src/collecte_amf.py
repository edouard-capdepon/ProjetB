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
    "uin_idt_uin, uin_dat_amf, informationdeposee_inf_dat_emt,"
    " informationdeposee_inf_tit_inf, informationdeposee_inf_stp_inf,"
    " identificationsociete_iso_cd_isi, identificationsociete_iso_nom_soc,"
    " identificationsociete_iso_code_tkr_iso_cd_tkr,"
    " identificationsociete_iso_pay_ss, identificationsociete_iso_cd_lei,"
    " identificationsociete_iso_url_int, cac40,"
    " informationdeposee_inf_lng_inf, identificationdiffuseur_idi_cod_dif,"
    " type_d_information, sous_type_d_information, url_de_recuperation"
)


def premier_code(valeur) -> str | None:
    """stp_inf arrive en liste (["006000", "006000"]) ou en chaîne."""
    if isinstance(valeur, list):
        return valeur[0] if valeur else None
    return valeur or None


def depart(cx) -> date:
    """Point de reprise.

    Un argument « --depuis AAAA-MM-JJ » force une fenêtre : c'est ce qui
    permet de recompléter l'historique après l'ajout d'un champ, puisque
    le collecteur met désormais à jour les lignes déjà connues.
    """
    if "--depuis" in sys.argv:
        return date.fromisoformat(sys.argv[sys.argv.index("--depuis") + 1])
    ligne = cx.execute("SELECT max(date_amf)::date FROM depot").fetchone()
    if ligne and ligne[0]:
        return ligne[0]  # la journée est relue en entier, la mise à jour est idempotente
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
    """Insère ou met à jour un dépôt. Renvoie True si la ligne est nouvelle.

    La mise à jour plutôt que l'ignorance du doublon rend le collecteur
    idempotent : relancer une période déjà collectée complète les champs
    ajoutés depuis, au lieu de laisser des trous définitifs.
    """
    isin = r.get("identificationsociete_iso_cd_isi")
    nom = r.get("identificationsociete_iso_nom_soc")
    vu = r.get("uin_dat_amf")
    pays = (r.get("identificationsociete_iso_pay_ss") or "").upper() or None

    if isin and nom:
        cx.execute(
            """INSERT INTO societe (isin, nom, mnemonique, pays, lei, site_web,
                                    cac40, premier_vu, dernier_vu)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (isin) DO UPDATE
                 SET nom         = EXCLUDED.nom,
                     mnemonique  = COALESCE(EXCLUDED.mnemonique, societe.mnemonique),
                     pays        = COALESCE(EXCLUDED.pays, societe.pays),
                     lei         = COALESCE(EXCLUDED.lei, societe.lei),
                     site_web    = COALESCE(EXCLUDED.site_web, societe.site_web),
                     cac40       = COALESCE(EXCLUDED.cac40, societe.cac40),
                     premier_vu  = LEAST(societe.premier_vu, EXCLUDED.premier_vu),
                     dernier_vu  = GREATEST(societe.dernier_vu, EXCLUDED.dernier_vu)""",
            (isin, nom, r.get("identificationsociete_iso_code_tkr_iso_cd_tkr"),
             pays, r.get("identificationsociete_iso_cd_lei"),
             r.get("identificationsociete_iso_url_int"),
             bool(r.get("cac40")) if r.get("cac40") is not None else None,
             vu, vu),
        )

    ligne = cx.execute(
        """INSERT INTO depot (uin, isin, nom_depose, date_amf, date_emission,
                              titre, type_info, sous_type, code_stp, langue,
                              diffuseur, url_document, source)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (uin) DO UPDATE
             SET titre         = COALESCE(EXCLUDED.titre, depot.titre),
                 date_emission = COALESCE(EXCLUDED.date_emission, depot.date_emission),
                 code_stp      = COALESCE(EXCLUDED.code_stp, depot.code_stp),
                 url_document  = COALESCE(EXCLUDED.url_document, depot.url_document)
           RETURNING (xmax = 0) AS nouvelle""",
        (r.get("uin_idt_uin"), isin, nom, vu,
         r.get("informationdeposee_inf_dat_emt"),
         r.get("informationdeposee_inf_tit_inf"),
         r.get("type_d_information"), r.get("sous_type_d_information"),
         premier_code(r.get("informationdeposee_inf_stp_inf")),
         r.get("informationdeposee_inf_lng_inf"),
         r.get("identificationdiffuseur_idi_cod_dif"),
         r.get("url_de_recuperation"), SOURCE),
    ).fetchone()
    return bool(ligne[0])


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
    print(f"{lus} dépôts lus, {inseres} nouveaux, {lus - inseres} mis à jour")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
