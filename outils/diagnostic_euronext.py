#!/usr/bin/env python3
"""Confronte yfinance à Euronext, source indépendante.

Le diagnostic précédent a montré que l'historique, le dernier prix et la
capitalisation de yfinance disent tous la même chose — y compris quand
c'est faux. Les comparer entre eux ne prouve rien. Il faut un tiers.

Euronext opère le marché : c'est la référence. Pas d'API documentée ni de
clé, donc on interroge la page de l'instrument et on y cherche le dernier
cours. Fragile par nature — d'où ce diagnostic avant toute mise en
production.
"""
from __future__ import annotations

import pathlib
import re
import sys

import requests
import yfinance as yf

# Avant l'import de commun : Python place sur le chemin le dossier du
# script, pas le répertoire courant.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from commun import connexion  # noqa: E402

MICS = ["XPAR", "ALXP", "XMLI"]  # réglementé, Growth, Access
PAGE = "https://live.euronext.com/en/product/equities/{isin}-{mic}"
ENTETES = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"}

TEMOINS = ["AM", "BIG", "ALDNE", "ALHPI", "ALTOO", "ALEUP", "RMS"]


def cours_euronext(isin: str):
    """(cours, mic) ou (None, motif)."""
    for mic in MICS:
        try:
            rep = requests.get(PAGE.format(isin=isin, mic=mic),
                               headers=ENTETES, timeout=20)
        except Exception as err:
            return None, f"!{type(err).__name__}"
        if rep.status_code != 200:
            continue
        # Le dernier cours figure dans un bloc identifié par sa classe.
        trouve = re.search(
            r'id="header-instrument-price"[^>]*>\s*([\d\s.,]+)', rep.text)
        if not trouve:
            trouve = re.search(r'data-last["\']?\s*[:=]\s*["\']([\d.,]+)', rep.text)
        if trouve:
            brut = trouve.group(1).replace(" ", "").replace(" ", "").replace(",", ".")
            try:
                return float(brut), mic
            except ValueError:
                pass
        return None, f"{mic}: page lue, cours introuvable"
    return None, "introuvable sur les trois marchés"


def main() -> int:
    cx = connexion()
    lignes = cx.execute(
        "SELECT mnemonique, isin, nom FROM societe WHERE mnemonique = ANY(%s)",
        (TEMOINS,)).fetchall()

    print(f"{'ticker':<9} {'ISIN':<14} {'yfinance':>11} {'euronext':>11} "
          f"{'écart':>9}  marché")
    print("-" * 70)
    for mnemo, isin, nom in sorted(lignes):
        try:
            serie = yf.Ticker(f"{mnemo}.PA").history(period="5d", auto_adjust=False)
            yahoo = float(serie["Close"].iloc[-1]) if not serie.empty else None
        except Exception:
            yahoo = None
        euronext, marche = cours_euronext(isin)

        if yahoo and euronext:
            rapport = euronext / yahoo
            ecart = f"x{rapport:,.1f}" if rapport > 1.5 or rapport < 0.67 else "ok"
        else:
            ecart = "—"
        print(f"{mnemo:<9} {isin:<14} "
              f"{yahoo if yahoo else '—':>11} {euronext if euronext else '—':>11} "
              f"{ecart:>9}  {marche}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
