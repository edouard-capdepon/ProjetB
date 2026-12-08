#!/usr/bin/env python3
"""Service HTTP local : génère le rapport à la demande et le met en archive.

Remplace le service de fichiers statiques, qui avait un défaut sérieux :
si la génération échouait, le fichier de la veille restait en place et
n8n l'envoyait sans rien remarquer. Un rapport périmé qui se présente
comme frais est pire qu'un rapport absent.

Ici, chaque appel régénère. Et avant de régénérer, on vérifie que la
collecte a bien tourné : si les données ont vieilli, le service répond
503 plutôt que de servir une vue trompeuse. n8n échoue alors franchement
et prévient, au lieu d'envoyer un courriel rassurant et faux.

Écoute uniquement sur l'adresse du conteneur. Rien n'est exposé au-delà
du réseau local.

Usage : service_web.py [adresse] [port]
"""
from __future__ import annotations

import json
import re
import sys
import traceback
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from commun import connexion
from rapport import collecte, en_html, en_texte

ARCHIVES = Path("/opt/smallcaps/rapports")
PERIME_H = 36          # au-delà, les données sont réputées périmées
JOURS_DEFAUT = 1
DATE_VALIDE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fraicheur(cx) -> tuple[bool, dict]:
    """(données utilisables, détail par source)."""
    lignes = cx.execute(
        """SELECT source, max(fin) FROM collecte
           WHERE erreur IS NULL AND fin IS NOT NULL GROUP BY source"""
    ).fetchall()
    detail, bon = {}, False
    maintenant = datetime.now(timezone.utc)
    for source, fin in lignes:
        heures = (maintenant - fin).total_seconds() / 3600
        detail[source] = {"derniere_reussite": fin.isoformat(),
                          "il_y_a_heures": round(heures, 1),
                          "a_jour": heures <= PERIME_H}
        if source == "info-financiere" and heures <= PERIME_H:
            bon = True
    return bon, detail


def barre_archives() -> str:
    fichiers = sorted((f for f in ARCHIVES.glob("????-??-??.html")), reverse=True)[:14]
    liens = " · ".join(
        f'<a href="/archives/{f.stem}.html" style="color:#1a4480">{f.stem[8:]}/{f.stem[5:7]}</a>'
        for f in fichiers)
    return (f'<div style="max-width:860px;margin:0 auto 14px;padding:9px 12px;'
            f'background:#fff;border:1px solid #e3e3e0;font:13px -apple-system,'
            f'Segoe UI,Helvetica,Arial,sans-serif">'
            f'<b>Archives</b> &nbsp;{liens or "aucune pour l\'instant"}'
            f' &nbsp;·&nbsp; <a href="/sante" style="color:#777">santé</a></div>')


class Service(BaseHTTPRequestHandler):
    server_version = "smallcaps/1.0"

    def log_message(self, formule, *args):          # journalisé par systemd
        sys.stderr.write(f"{self.address_string()} {formule % args}\n")

    def _repond(self, code: int, corps: bytes, type_mime="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", type_mime)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def _rapport(self, jours: int, avec_barre: bool):
        cx = connexion()
        utilisable, detail = fraicheur(cx)
        if not utilisable:
            message = ("Données périmées : aucune collecte réussie de "
                       f"l'information réglementée depuis plus de {PERIME_H} h.\n\n"
                       + json.dumps(detail, indent=2, ensure_ascii=False))
            self._repond(503, message.encode(), "text/plain; charset=utf-8")
            return

        donnees = collecte(cx, jours)
        html = en_html(*donnees, jours)

        # Archive du jour, écrasée si on régénère plusieurs fois.
        try:
            ARCHIVES.mkdir(parents=True, exist_ok=True)
            (ARCHIVES / f"{date.today():%Y-%m-%d}.html").write_text(html, encoding="utf-8")
        except OSError as err:
            sys.stderr.write(f"archive non écrite : {err}\n")

        if avec_barre:
            html = html.replace("<body", "<body", 1)
            corps = html.split("<body", 1)
            ouvrante, reste = corps[0], corps[1]
            fin_balise = reste.index(">") + 1
            html = (ouvrante + "<body" + reste[:fin_balise]
                    + barre_archives() + reste[fin_balise:])
        self._repond(200, html.encode())

    def do_GET(self):
        chemin = self.path.split("?", 1)[0].rstrip("/") or "/"
        try:
            if chemin in ("/", "/index.html"):
                self._rapport(JOURS_DEFAUT, avec_barre=True)

            elif chemin == "/jour":
                # Destiné à n8n : pas de barre de navigation, dont les liens
                # pointeraient vers une adresse privée injoignable depuis
                # un téléphone.
                self._rapport(JOURS_DEFAUT, avec_barre=False)

            elif chemin == "/semaine":
                self._rapport(7, avec_barre=True)

            elif chemin == "/texte":
                cx = connexion()
                donnees = collecte(cx, JOURS_DEFAUT)
                self._repond(200, en_texte(*donnees, JOURS_DEFAUT).encode(),
                             "text/plain; charset=utf-8")

            elif chemin == "/sante":
                cx = connexion()
                utilisable, detail = fraicheur(cx)
                compte = cx.execute(
                    "SELECT (SELECT count(*) FROM societe WHERE actif),"
                    " (SELECT count(*) FROM depot), (SELECT count(*) FROM cours)"
                ).fetchone()
                etat = {"utilisable": utilisable, "seuil_peremption_h": PERIME_H,
                        "societes_actives": compte[0], "depots": compte[1],
                        "seances": compte[2], "collectes": detail}
                self._repond(200 if utilisable else 503,
                             json.dumps(etat, indent=2, ensure_ascii=False).encode(),
                             "application/json; charset=utf-8")

            elif chemin.startswith("/archives/"):
                nom = Path(chemin).name
                if not DATE_VALIDE.match(nom.removesuffix(".html")):
                    self._repond(400, b"nom d'archive invalide", "text/plain")
                    return
                fichier = ARCHIVES / nom
                if not fichier.is_file():
                    self._repond(404, b"archive absente", "text/plain")
                    return
                self._repond(200, fichier.read_bytes())

            else:
                self._repond(404, b"chemin inconnu", "text/plain")

        except Exception:
            trace = traceback.format_exc()
            sys.stderr.write(trace)
            self._repond(500, f"erreur de generation\n\n{trace}".encode(),
                         "text/plain; charset=utf-8")


def main() -> int:
    adresse = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.40"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8080
    serveur = ThreadingHTTPServer((adresse, port), Service)
    print(f"smallcaps à l'écoute sur http://{adresse}:{port}/", flush=True)
    serveur.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
