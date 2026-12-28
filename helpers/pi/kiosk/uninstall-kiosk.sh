#!/bin/sh
# Removes the Habitboard kiosk and its backlight helper for the current user, for example because a home
# screen takes over the display. The server on the same computer is not touched. Safe to run again.
set -eu

[ "$(id -u)" -ne 0 ] || { echo "Run this as the desktop user, not root." >&2; exit 1; }
[ $# -eq 0 ] || { echo "Usage: uninstall-kiosk.sh" >&2; exit 2; }

units=$HOME/.config/systemd/user
autostart=$HOME/.config/labwc/autostart

# The backlight helper puts the brightness back when it stops.
systemctl --user stop habitboard-backlight habitboard-kiosk 2>/dev/null || true
rm -f "$units/habitboard-kiosk.service" "$units/habitboard-backlight.service" \
    "$HOME/.local/bin/habitboard-kiosk" "$HOME/.local/bin/habitboard-backlight" \
    "$HOME/.local/share/habitboard/waiting.html" "$HOME/.config/habitboard/kiosk.env"
rm -rf "$HOME/.local/state/habitboard/chromium"
systemctl --user daemon-reload

if [ -f "$autostart" ] && grep -qF habitboard-kiosk.service "$autostart"; then
    kept=$(mktemp)
    grep -vF habitboard-kiosk.service "$autostart" > "$kept" || true # Nothing may be left.
    cat "$kept" > "$autostart"
    rm -f "$kept"
fi

echo "Kiosk removed. Its touch settings in $HOME/.config/labwc/rc.xml are still there."
