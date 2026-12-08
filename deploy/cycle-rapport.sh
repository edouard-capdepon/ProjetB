#!/bin/bash
# Cycle du matin : le rapport de la veille, écrit là où n8n viendra le lire.
set -u
cd /opt/smallcaps/app/src || exit 1
exec /opt/smallcaps/.venv/bin/python rapport.py 1 \
     --html /opt/smallcaps/rapports/jour.html
