#!/usr/bin/env python3
"""Cours de clôture et nombre d'actions, via yfinance.

Source officieuse : elle peut casser du jour au lendemain. Les échecs sont
comptés par société plutôt que réessayés sans fin, et un cours absent reste
absent — on ne l'interpole pas.

Usage :
    collecte_cours.py [--jours N] [--actions]

  --jours N   profondeur d'historique à demander (défaut 7)
  --actions   rafraîchit aussi le nombre d'actions et la devise, pour les
              sociétés dont la donnée manque ou date de plus de 30 jours.
              Une requête par société : à lancer une fois par semaine, pas
              tous les jours.
"""
from __future__ import annotations

import sys
import time
from datetime import date, timedelta

import yfinance as yf

from commun import connexion, ferme_collecte, maintenant, ouvre_collecte, tolere_tuyau_ferme

SOURCE = "yfinance"
LOT = 50            # tickers par requête groupée
PAUSE = 2.0         # secondes entre deux lots, pour ne pas se faire jeter
ECHECS_MAX = 5      # au-delà, on cesse d'interroger ce ticker
AGE_ACTIONS = 30    # jours


def arg(nom: str, defaut):
    return type(defaut)(sys.argv[sys.argv.index(nom) + 1]) if nom in sys.argv else defaut


def univers(cx) -> list[tuple[str, str]]:
    """(isin, ticker) des sociétés françaises interrogeables."""
    lignes = cx.execute(
        """SELECT isin, coalesce(ticker_yahoo, mnemonique || '.PA')
           FROM societe
           WHERE mnemonique IS NOT NULL
             AND actif
             AND coalesce(pays, 'FR') = 'FR'
             AND echecs_yahoo < %s
           ORDER BY isin""",
        (ECHECS_MAX,),
    ).fetchall()
    return [(i, t) for i, t in lignes]


def enregistre_seances(cx, isin: str, cadre) -> int:
    n = 0
    for horodate, ligne in cadre.iterrows():
        cloture = ligne.get("Close")
        if cloture is None or cloture != cloture:   # NaN : séance sans cotation
            continue
        cx.execute(
            """INSERT INTO cours (isin, seance, ouverture, haut, bas, cloture, volume, source)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (isin, seance) DO UPDATE
                 SET cloture = EXCLUDED.cloture,
                     volume  = EXCLUDED.volume,
                     collecte_le = now()""",
            (isin, horodate.date(),
             _nombre(ligne.get("Open")), _nombre(ligne.get("High")),
             _nombre(ligne.get("Low")), _nombre(cloture),
             int(ligne["Volume"]) if ligne.get("Volume") == ligne.get("Volume") else None,
             SOURCE),
        )
        n += 1
    return n


def _nombre(valeur):
    return None if valeur is None or valeur != valeur else float(valeur)


def marque_echec(cx, isin: str):
    cx.execute(
        "UPDATE societe SET echecs_yahoo = echecs_yahoo + 1, essai_yahoo_le = now() WHERE isin = %s",
        (isin,),
    )


def marque_succes(cx, isin: str, ticker: str):
    cx.execute(
        "UPDATE societe SET echecs_yahoo = 0, essai_yahoo_le = now(), ticker_yahoo = %s WHERE isin = %s",
        (ticker, isin),
    )


def collecte_seances(cx, paires, jours: int) -> tuple[int, int]:
    lus = ecrits = 0
    debut = date.today() - timedelta(days=jours)
    for depart in range(0, len(paires), LOT):
        lot = paires[depart:depart + LOT]
        tickers = [t for _, t in lot]
        try:
            donnees = yf.download(tickers, start=debut, group_by="ticker",
                                  auto_adjust=False, progress=False, threads=True)
        except Exception as err:
            print(f"  lot {depart // LOT}: {type(err).__name__}: {err}", file=sys.stderr)
            continue

        for isin, ticker in lot:
            try:
                cadre = donnees[ticker] if len(tickers) > 1 else donnees
                cadre = cadre.dropna(how="all")
            except KeyError:
                cadre = None
            if cadre is None or cadre.empty:
                marque_echec(cx, isin)
                continue
            lus += len(cadre)
            ecrits += enregistre_seances(cx, isin, cadre)
            marque_succes(cx, isin, ticker)
        cx.commit()
        print(f"  {min(depart + LOT, len(paires))}/{len(paires)} tickers, {ecrits} séances")
        time.sleep(PAUSE)
    return lus, ecrits


def collecte_actions(cx) -> int:
    """Nombre d'actions et devise. Une requête par société : à espacer."""
    lignes = cx.execute(
        """SELECT isin, coalesce(ticker_yahoo, mnemonique || '.PA')
           FROM societe
           WHERE mnemonique IS NOT NULL AND actif AND echecs_yahoo < %s
             AND (nb_actions IS NULL OR nb_actions_le < now() - make_interval(days => %s))
           ORDER BY nb_actions_le NULLS FIRST""",
        (ECHECS_MAX, AGE_ACTIONS),
    ).fetchall()

    obtenus = 0
    for numero, (isin, ticker) in enumerate(lignes, 1):
        try:
            rapide = yf.Ticker(ticker).fast_info
            actions = rapide.get("shares") or rapide.get("sharesOutstanding")
            devise = rapide.get("currency")
        except Exception:
            actions = devise = None
        if actions:
            cx.execute(
                "UPDATE societe SET nb_actions = %s, devise = %s, nb_actions_le = now() WHERE isin = %s",
                (int(actions), devise, isin),
            )
            obtenus += 1
        if numero % 25 == 0:
            cx.commit()
            print(f"  actions : {numero}/{len(lignes)}, {obtenus} obtenues")
            time.sleep(PAUSE)
    cx.commit()
    return obtenus


def main() -> int:
    tolere_tuyau_ferme()
    cx = connexion()
    ident = ouvre_collecte(cx, SOURCE)
    try:
        paires = univers(cx)
        print(f"{len(paires)} sociétés interrogeables")
        lus, ecrits = collecte_seances(cx, paires, arg("--jours", 7))
        if "--actions" in sys.argv:
            obtenus = collecte_actions(cx)
            print(f"{obtenus} nombres d'actions mis à jour")
    except Exception as err:
        cx.rollback()
        ferme_collecte(cx, ident, 0, 0, f"{type(err).__name__}: {err}"[:500])
        raise
    ferme_collecte(cx, ident, lus, ecrits)
    print(f"{lus} séances lues, {ecrits} enregistrées")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
