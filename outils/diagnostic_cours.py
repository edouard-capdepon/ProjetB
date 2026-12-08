#!/usr/bin/env python3
"""Compare les sources de prix de yfinance sur quelques titres témoins.

Dassault Aviation sert d'étalon : sa capitalisation réelle est de l'ordre
de 25 Md€. Bigben et Dont'Nod sortent cent fois trop bas. Ce script met
côte à côte le cours brut, le cours réparé, et ce que yfinance annonce
lui-même comme dernier prix et comme capitalisation — de quoi savoir à
quoi se fier avant de corriger le collecteur.
"""
import yfinance as yf

TEMOINS = ["AM.PA", "BIG.PA", "ALDNE.PA", "ALHPI.PA", "ALTOO.PA", "ALEUP.PA", "RMS.PA"]

print(f"{'ticker':<10} {'brut':>12} {'réparé':>12} {'fast.last':>12} "
      f"{'fast.cap M€':>12} {'actions':>14}")
print("-" * 78)

for ticker in TEMOINS:
    valeur = yf.Ticker(ticker)
    ligne = {}
    for etiquette, repare in (("brut", False), ("réparé", True)):
        try:
            serie = valeur.history(period="5d", auto_adjust=False, repair=repare)
            ligne[etiquette] = float(serie["Close"].iloc[-1]) if not serie.empty else None
        except Exception as err:
            ligne[etiquette] = f"!{type(err).__name__}"
    try:
        rapide = valeur.fast_info
        dernier = rapide.get("lastPrice") or rapide.get("last_price")
        cap = rapide.get("marketCap") or rapide.get("market_cap")
        actions = rapide.get("shares") or rapide.get("sharesOutstanding")
    except Exception:
        dernier = cap = actions = None

    def fmt(v, n=4):
        return f"{v:>12.{n}f}" if isinstance(v, (int, float)) else f"{str(v):>12}"

    print(f"{ticker:<10} {fmt(ligne['brut'])} {fmt(ligne['réparé'])} {fmt(dernier)} "
          f"{fmt(cap / 1e6 if isinstance(cap, (int, float)) else None, 0)} "
          f"{str(actions):>14}")
