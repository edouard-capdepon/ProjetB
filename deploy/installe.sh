#!/bin/bash
# À lancer en root dans le conteneur, une seule fois.
set -euo pipefail
cd "$(dirname "$0")"

chmod +x cycle-collecte.sh cycle-rapport.sh
install -d -o smallcaps -g smallcaps /opt/smallcaps/rapports
cp smallcaps-*.service smallcaps-*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now smallcaps-collecte.timer smallcaps-rapport.timer smallcaps-web.service
systemctl list-timers --no-pager 'smallcaps-*'
