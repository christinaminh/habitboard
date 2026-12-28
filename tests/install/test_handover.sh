#!/bin/sh
# Tests how a home screen takes over, with stand-ins for systemd, the installer and the route command.
# Safe to run anywhere: it only changes a folder of its own.
set -eu

cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" CALLS="$work/calls"
mkdir -p "$HOME/.config/labwc" "$HOME/.config/habitboard" "$work/bin" "$work/bundle"
fail() { echo "FAILED: $*" >&2; cat "$CALLS" >&2; exit 1; }
same() { [ "$2" = "$3" ] || fail "$1: expected '$2', got '$3'"; }

cat > "$work/bin/systemctl" <<'EOF'
#!/bin/sh
echo "systemctl $*" >> "$CALLS"
EOF
cp -R deploy helpers "$work/bundle/"
cat > "$work/bundle/install.sh" <<'EOF'
echo "install $*" >> "$CALLS"
EOF
cat > "$work/route" <<'EOF'
#!/bin/sh
echo "route $*" >> "$CALLS"
grep -q 'handle_path /habits/' "$2" || exit 9
[ -z "${REFUSE:-}" ] || { echo "refused" >&2; exit 1; }
EOF
chmod +x "$work/bin/systemctl" "$work/route"
PATH=$work/bin:$PATH
export PATH
behind() { : > "$CALLS"; sh "$work/bundle/deploy/behind-home-screen.sh" 8080 "$@" 2>"$work/errors"; }
export INSTALL_APP_ROUTE="$work/missing"

echo "== Without a home screen, the address stays and a warning says so"
behind manage_displays=false
same "a new install" "install --set manage_displays=false --port 8080" "$(cat "$CALLS")"
grep -q Warning "$work/errors" || fail "no warning"
touch "$HOME/.config/habitboard/config.yaml"
behind
same "an upgrade" "install " "$(cat "$CALLS")"

echo "== With one, the board moves first and then gets its route"
INSTALL_APP_ROUTE=$work/route
behind manage_displays=false keyboard_screens=kitchen,hallway
same "the order" "install --set manage_displays=false --set keyboard_screens=kitchen,hallway --set host=127.0.0.1 --set port=8200
route habits deploy/caddy/habits.caddy" "$(cat "$CALLS")"
if (export REFUSE=1; behind); then fail "a refused route was accepted"; fi
rm "$HOME/.config/habitboard/config.yaml"
behind
same "a new install behind one" "install --port 8200 --set host=127.0.0.1 --set port=8200" "$(head -1 "$CALLS")"

echo "== The kiosk goes, and what is not its own stays"
share=$HOME/.local/share/habitboard units=$HOME/.config/systemd/user
mkdir -p "$share/data" "$units" "$HOME/.local/bin" "$HOME/.local/state/habitboard/chromium"
printf 'other-program &\nsystemctl --user restart habitboard-kiosk.service &\n' > "$HOME/.config/labwc/autostart"
own="$share/waiting.html $units/habitboard-kiosk.service $units/habitboard-backlight.service
$HOME/.local/bin/habitboard-kiosk $HOME/.local/bin/habitboard-backlight $HOME/.config/habitboard/kiosk.env"
others="$share/data/habitboard.db $units/habitboard.service $HOME/.local/bin/habitboard
$HOME/.config/habitboard/config.yaml $HOME/.config/labwc/rc.xml"
for file in $own $others; do echo x > "$file"; done
for _ in 1 2; do
    : > "$CALLS"
    sh helpers/pi/kiosk/uninstall-kiosk.sh > /dev/null
    for file in $own; do [ ! -e "$file" ] || fail "$file is left"; done
    for file in $others; do [ -f "$file" ] || fail "$file is gone"; done
    [ ! -e "$HOME/.local/state/habitboard/chromium" ] || fail "the browser's files are left"
    same "autostart" "other-program &" "$(cat "$HOME/.config/labwc/autostart")"
    grep -q "stop habitboard-backlight habitboard-kiosk" "$CALLS" || fail "it was not stopped"
done
echo "All good"
