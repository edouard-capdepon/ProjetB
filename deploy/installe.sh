#!/bin/bash
# À lancer en root dans le conteneur. Rejouable sans dommage.
set -euo pipefail
cd "$(dirname "$0")"

chmod +x cycle-collecte.sh
install -d -o smallcaps -g smallcaps /opt/smallcaps/rapports

# Le rapport n'est plus sur minuteur : n8n le déclenche à la demande.
systemctl disable --now smallcaps-rapport.timer 2>/dev/null || true
rm -f /etc/systemd/system/smallcaps-rapport.{service,timer}

cp smallcaps-collecte.service smallcaps-collecte.timer smallcaps-web.service \
   /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now smallcaps-collecte.timer
systemctl restart smallcaps-web.service

sleep 2
systemctl --no-pager --lines=5 status smallcaps-web.service || true
systemctl list-timers --no-pager 'smallcaps-*'
