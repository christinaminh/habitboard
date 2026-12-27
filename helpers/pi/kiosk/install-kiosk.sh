#!/bin/sh
# Sets up the Habitboard kiosk for the current user on Raspberry Pi OS (labwc).
# Usage: install-kiosk.sh --url http://server:port/screen/x [--no-backlight]
# At night the backlight follows the screen's settings, unless --no-backlight. Safe to run again.
set -eu

url="" backlight=1
while [ $# -gt 0 ]; do
    case $1 in
        --url) url=${2:?--url needs a value}; shift 2 ;;
        --no-backlight) backlight=""; shift ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done
[ -n "$url" ] || { echo "Usage: install-kiosk.sh --url http://server:port/screen/x" >&2; exit 2; }
[ "$(id -u)" -ne 0 ] || { echo "Run this as the desktop user, not root." >&2; exit 1; }

here=$(cd "$(dirname "$0")" && pwd)
config=$HOME/.config/habitboard
share=$HOME/.local/share/habitboard
labwc=$HOME/.config/labwc
units=$HOME/.config/systemd/user
mkdir -p "$config" "$share" "$labwc" "$units" "$HOME/.local/bin" "$HOME/.local/state/habitboard"

install -m 755 "$here/habitboard-kiosk" "$HOME/.local/bin/habitboard-kiosk"
install -m 644 "$here/habitboard-kiosk.service" "$units/habitboard-kiosk.service"
install -m 644 "$here/waiting.html" "$share/waiting.html"
if [ -n "$backlight" ]; then
    install -m 755 "$here/habitboard-backlight" "$HOME/.local/bin/habitboard-backlight"
    install -m 644 "$here/habitboard-backlight.service" "$units/habitboard-backlight.service"
else
    systemctl --user stop habitboard-backlight 2>/dev/null || true
    rm -f "$HOME/.local/bin/habitboard-backlight" "$units/habitboard-backlight.service"
fi

printf 'KIOSK_URL="%s"\n' "$url" > "$config/kiosk.env"

python3 "$here/configure_labwc.py" "$labwc/rc.xml"

line='systemctl --user import-environment WAYLAND_DISPLAY DISPLAY; systemctl --user restart habitboard-kiosk.service &'
touch "$labwc/autostart"
grep -qF habitboard-kiosk.service "$labwc/autostart" || printf '%s\n' "$line" >> "$labwc/autostart"

systemctl --user daemon-reload
echo "Kiosk installed: $url"
command -v chromium >/dev/null || echo "Chromium is not installed yet; the kiosk will not start until it is."
