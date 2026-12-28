#!/bin/sh
# Tests install.sh for real: install, crash, upgrade, a broken upgrade, restore and uninstall.
# It changes the current user's Habitboard, so only run it on a machine made for testing.
set -eu

[ -n "${CI:-}" ] || { echo "This is for CI, because it removes your Habitboard." >&2; exit 1; }
cd "$(dirname "$0")/../.."
XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export XDG_RUNTIME_DIR
work=$(mktemp -d)
home=$HOME/.local/share/habitboard
url=http://127.0.0.1:8099/api/v1

step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*" >&2; journalctl --user-unit habitboard -n 30 --no-pager || true; exit 1; }
wait_for() { for _ in $(seq 40); do curl -fs "$url/$1" >/dev/null && return; sleep 0.5; done; fail "no answer"; }
people() { curl -fs "$url/board" | python3 -c 'import json,sys; print(*[p["name"] for p in json.load(sys.stdin)["people"]])'; }
schema() { python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("PRAGMA user_version").fetchone()[0])' "$home/data/habitboard.db"; }

scripts/bundle.sh "$work/good"
export HABITBOARD_DOWNLOAD="file://$work/good"

step "Refuses a port that is taken, and leaves nothing behind"
python3 -m http.server 8098 >/dev/null 2>&1 &
other=$!
sleep 1
if sh install.sh --port 8098; then fail "it used a taken port"; fi
kill "$other"
[ ! -e "$home/current" ] || fail "a version was left in use"
[ -z "$(ls "$home/versions")" ] || fail "a version was left behind"

step "Installs from a pipe, like curl | sh"
(cd / && sh -s -- --port 8099) < install.sh
wait_for health
curl -fs "$url/setup" -H 'Content-Type: application/json' -o /dev/null -d '{
    "household": {"name": "Test", "time_zone": "UTC", "week_start": 0}, "password": "a long password",
    "people": [{"name": "Ada", "color": "#0f766e"}]}'
[ "$(systemctl --user is-enabled habitboard)" = enabled ] || fail "it does not start by itself"
[ "$(loginctl show-user "$(id -un)" -p Linger --value)" = yes ] || fail "it needs someone to log in"
[ "$(stat -c %a "$home/data/habitboard.db")" = 600 ] || fail "others can read the database"

step "Comes back after a crash"
systemctl --user kill -s KILL habitboard
sleep 4
wait_for board

step "Backs up"
"$HOME/.local/bin/habitboard" --backup
backup=$(ls "$home"/data/backups/habitboard-*.db)
cp "$backup" "$work/backup.db"

step "Upgrades and keeps the household"
sh "$home/current/install.sh"
[ "$(people)" = Ada ] || fail "the household is gone"
[ "$(find "$home/versions" -mindepth 1 -maxdepth 1 | wc -l)" = 1 ] || fail "old versions are left"

step "Changes settings, and goes back if the server cannot use them"
config=$HOME/.config/habitboard/config.yaml
sh install.sh --set manage_displays=false --set "keyboard_screens=kitchen,hallway" --set host=127.0.0.1
curl -fs "$url/board" >/dev/null || fail "it does not answer"
grep -qx 'manage_displays: false' "$config" || fail "the new setting is missing"
grep -qx 'keyboard_screens: "kitchen,hallway"' "$config" || fail "the text is missing"
grep -q '^# Habitboard server settings' "$config" || fail "the comments are gone"
[ "$(grep -c '^host:' "$config")" = 1 ] || fail "the host is there twice"
cp "$config" "$work/config.yaml"
for wrong in nonsense=1 port=many host=192.0.2.1; do
    if sh install.sh --set "$wrong"; then fail "$wrong was accepted"; fi
    cmp "$config" "$work/config.yaml" || fail "$wrong was not taken back"
    wait_for board
done

step "Goes back when an upgrade is broken"
before=$(readlink "$home/current") version=$(schema)
mkdir "$work/broken"
tar -xzf "$work/good/habitboard.tar.gz" -C "$work/broken"
python3 - "$work"/broken/habitboard/*.whl "$((version + 1))" <<'EOF'
import sys, zipfile
name, version = sys.argv[1:]
with zipfile.ZipFile(name) as wheel:
    files = {item: wheel.read(item) for item in wheel.namelist()}
# It empties a table, and then does not start.
files[f"habitboard/storage/migrations/{int(version):04}_broken.sql"] = b"DELETE FROM people;"
files["habitboard/server.py"] += b"\n\ndef run(self): raise SystemExit('broken on purpose')\nServer.run = run\n"
with zipfile.ZipFile(name, "w") as wheel:
    for item, data in files.items():
        wheel.writestr(item, data)
EOF
if sh "$work/broken/habitboard/install.sh"; then fail "the broken version was accepted"; fi
wait_for board
[ "$(readlink "$home/current")" = "$before" ] || fail "it did not go back"
[ "$(schema)" = "$version" ] || fail "the database was not brought back"
[ "$(people)" = Ada ] || fail "the household was not brought back"

step "Uninstalls, keeps the data, and picks it up again"
sh "$home/current/install.sh" --uninstall
if curl -fs "$url/health"; then fail "it is still running"; fi
[ -f "$home/data/habitboard.db" ] || fail "it removed the data"
[ ! -e "$home/current" ] || fail "it left the program"
sh install.sh
[ "$(people)" = Ada ] || fail "the household is gone"

step "Restores a backup on a new install"
systemctl --user stop habitboard
rm -r "$home/data"
"$HOME/.local/bin/habitboard" --restore "$work/backup.db"
systemctl --user start habitboard
wait_for board
[ "$(people)" = Ada ] || fail "the backup was not restored"

sh "$home/current/install.sh" --uninstall
rm -rf "$work"
echo "All good"
