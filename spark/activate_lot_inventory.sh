#!/usr/bin/env bash
set -euo pipefail
release=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
: "${LOT_ENV_FILE:?Set LOT_ENV_FILE to the private environment file}"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p -- "$units"

cat > "$units/omni-lot-inventory.service" <<EOF
[Unit]
Description=OMNI LOT inventory streaming projection

[Service]
Environment=LOT_ENV_FILE=$LOT_ENV_FILE
ExecStart=/bin/bash $release/run_lot_inventory.sh stream
Restart=on-failure
RestartSec=15

[Install]
WantedBy=default.target
EOF

cat > "$units/omni-lot-inventory-daily.service" <<EOF
[Unit]
Description=OMNI LOT inventory daily archives

[Service]
Type=oneshot
Environment=LOT_ENV_FILE=$LOT_ENV_FILE
ExecStart=/bin/bash $release/run_lot_inventory.sh daily
EOF

cat > "$units/omni-lot-inventory-daily.timer" <<'EOF'
[Unit]
Description=Publish OMNI LOT inventory archives every day

[Timer]
OnCalendar=*-*-* 00:10:00 Asia/Seoul
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl --user daemon-reload
systemctl --user enable omni-lot-inventory.service omni-lot-inventory-daily.timer
systemctl --user restart omni-lot-inventory.service omni-lot-inventory-daily.timer
