#!/bin/bash
# Cycle du soir : dépôts réglementaires, entretien, titres manquants, cours.
# Chaque étape est indépendante ; l'échec de l'une n'empêche pas les autres,
# et le journal des collectes en garde la trace.
set -u
cd /opt/smallcaps/app/src || exit 1
PY=/opt/smallcaps/.venv/bin/python

git -C /opt/smallcaps/app pull -q || echo "git pull : échec, on continue avec la version locale"

$PY collecte_amf.py        || echo "collecte_amf : échec"
$PY maintenance.py         || echo "maintenance : échec"
$PY extrait_titres.py 3    || echo "extrait_titres : échec"

# Le nombre d'actions une fois par semaine : une requête par société.
if [ "$(date +%u)" = "7" ]; then
    $PY collecte_cours.py --jours 7 --actions || echo "cours+actions : échec"
else
    $PY collecte_cours.py --jours 5           || echo "cours : échec"
fi
