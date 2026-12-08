"""Réglages et fonctions partagés par les collecteurs."""
from __future__ import annotations

import os
import signal
import sys
from datetime import datetime, timezone

import psycopg
import requests

# Connexion par socket local avec authentification peer : aucun mot de passe,
# donc aucun secret à tenir hors du dépôt.
DSN = os.environ.get("SMALLCAPS_DSN", "dbname=smallcaps")

API_AMF = (
    "https://www.info-financiere.gouv.fr/api/explore/v2.1"
    "/catalog/datasets/flux-amf-new-prod/records"
)

UA = "smallcaps-fauneaudin/0.1 (collecte personnelle)"
TIMEOUT = 30
PAGE = 100  # plafond de l'API Explore v2.1


def connexion():
    return psycopg.connect(DSN)


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


def session_http() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = UA
    return s


def ouvre_collecte(cx, source: str) -> int:
    ligne = cx.execute(
        "INSERT INTO collecte (source, debut) VALUES (%s, %s) RETURNING id",
        (source, maintenant()),
    ).fetchone()
    cx.commit()
    return ligne[0]


def ferme_collecte(cx, ident: int, lus: int, inseres: int, erreur: str | None = None):
    cx.execute(
        "UPDATE collecte SET fin = %s, lus = %s, inseres = %s, erreur = %s WHERE id = %s",
        (maintenant(), lus, inseres, erreur, ident),
    )
    cx.commit()


def tolere_tuyau_ferme() -> None:
    """Sans ça, un « | head » fait remonter un BrokenPipeError disgracieux."""
    try:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    except (AttributeError, ValueError):  # plateformes sans SIGPIPE
        pass
