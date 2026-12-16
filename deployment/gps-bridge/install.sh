#!/bin/sh
# First installation on the Edge host. Existing files are never overwritten.
set -eu
cd "$(dirname "$0")"
app=/opt/pv-guardian-gps
unit=/etc/systemd/system/gps-bridge.service
test "$(id -u)" = 0 || { echo "Eseguire da root." >&2; exit 1; }
for path in "$app" "$unit"; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        echo "Installazione esistente in $path. Nessuna modifica." >&2
        exit 1
    fi
done
systemctl is-active --quiet tailscaled.service
/usr/bin/python3 -IB -c 'import sys; sys.exit(sys.version_info < (3,7))'
/usr/bin/python3 -IB -c 'import runpy; m=runpy.run_path("gps_bridge.py"); print("IP Edge:",m["local_address"]())'
systemd-analyze verify "$PWD/gps-bridge.service"
install -d -m 0755 "$app"
install -m 0644 gps_bridge.py "$app/gps_bridge.py"
install -m 0644 gps-bridge.service "$unit"
systemctl daemon-reload
systemctl enable --now gps-bridge.service
systemctl --no-pager status gps-bridge.service
