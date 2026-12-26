#!/bin/sh
# Sets up the Habitboard kiosk for the current user on Raspberry Pi OS (labwc).
# Usage: install-kiosk.sh --name "Living room" [--url http://server:port/screen/x]
# Without --url it shows a local placeholder page. Safe to run again.
set -eu

name=Habitboard url=
while [ $# -gt 0 ]; do
    case $1 in
        --name) name=$2; shift 2 ;;
        --url) url=$2; shift 2 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done
[ "$(id -u)" -ne 0 ] || { echo "Run this as the desktop user, not root." >&2; exit 1; }

here=$(cd "$(dirname "$0")" && pwd)
config=$HOME/.config/habitboard
share=$HOME/.local/share/habitboard
labwc=$HOME/.config/labwc
units=$HOME/.config/systemd/user
mkdir -p "$config" "$share" "$labwc" "$units" "$HOME/.local/bin" "$HOME/.local/state/habitboard"

install -m 755 "$here/habitboard-kiosk" "$HOME/.local/bin/habitboard-kiosk"
install -m 644 "$here/habitboard-kiosk.service" "$units/habitboard-kiosk.service"
install -m 644 "$here/placeholder.html" "$share/placeholder.html"

if [ -z "$url" ]; then
    query=$(python3 -c 'import sys, urllib.parse as u; print(u.quote(sys.argv[1]))' "$name")
    url="file://$share/placeholder.html?name=$query"
fi
printf 'KIOSK_URL="%s"\n' "$url" > "$config/kiosk.env"

python3 "$here/configure_labwc.py" "$labwc/rc.xml"

line='systemctl --user import-environment WAYLAND_DISPLAY DISPLAY; systemctl --user restart habitboard-kiosk.service &'
touch "$labwc/autostart"
grep -qF habitboard-kiosk.service "$labwc/autostart" || printf '%s\n' "$line" >> "$labwc/autostart"

systemctl --user daemon-reload
echo "Kiosk installed: $url"
command -v chromium >/dev/null || echo "Chromium is not installed yet; the kiosk will not start until it is."
