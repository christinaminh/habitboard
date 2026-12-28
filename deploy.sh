#!/bin/sh
# Installs the last commit on your own devices, which are listed in deploy.local.env.
# Usage: deploy.sh [server] [kiosks]   Without a choice, only the server.
set -eu

cd "$(dirname "$0")"
[ -f deploy.local.env ] || { echo "Copy deploy.example.env to deploy.local.env first." >&2; exit 1; }
# shellcheck source=deploy.example.env
. ./deploy.local.env
ssh=${SSH:-ssh}

git diff-index --quiet HEAD -- || { echo "Commit your changes first. Only commits are deployed." >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
scripts/bundle.sh "$work"

# Unpack the bundle on a device, and run a command inside it.
run_on() {
    # shellcheck disable=SC2029 # The command is meant to be put together here.
    "$ssh" "$1" "set -e; work=\$(mktemp -d); trap 'rm -rf \"\$work\"' EXIT
        tar -xzf - -C \"\$work\"; cd \"\$work/habitboard\"; $2" < "$work/habitboard.tar.gz"
}

quote() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }

trim() { printf '%s' "$1" | sed 's/^ *//; s/ *$//'; }

# What the server's settings should say, if deploy.local.env does.
settings=""
case ${MANAGE_DISPLAYS:-} in
    '') ;;
    yes) settings=manage_displays=true ;;
    no) settings=manage_displays=false ;;
    *) echo "MANAGE_DISPLAYS must be yes or no" >&2; exit 1 ;;
esac
[ -z "${KEYBOARD_SCREENS+set}" ] || settings="$settings keyboard_screens=$(printf '%s' "$KEYBOARD_SCREENS" | tr -d ' ')"

# The settings as arguments, each after the option in $1.
arguments() { for setting in $settings; do printf ' %s %s' "$1" "$(quote "$setting")"; done; }

[ $# -gt 0 ] || set -- server
for target in "$@"; do
    case $target in
        server)
            echo "Server: $SERVER"
            if [ "${HOME_SCREEN:-no}" = yes ]; then
                run_on "$SERVER" "sh deploy/behind-home-screen.sh $(quote "$PORT")$(arguments '') </dev/null"
            else
                run_on "$SERVER" "sh install.sh --port $(quote "$PORT")$(arguments --set) </dev/null"
            fi
            ;;
        kiosks)
            printf '%s\n' "$KIOSKS" > "$work/kiosks"
            while IFS='|' read -r host url <&3; do
                host=$(trim "$host")
                [ -n "$host" ] || continue
                if [ "${MANAGE_DISPLAYS:-yes}" = no ]; then
                    echo "Removing the kiosk: $host"
                    run_on "$host" "sh helpers/pi/kiosk/uninstall-kiosk.sh </dev/null"
                    continue
                fi
                echo "Kiosk: $host"
                run_on "$host" "sh helpers/pi/kiosk/install-kiosk.sh --url $(quote "$(trim "$url")") </dev/null; systemctl --user try-restart habitboard-kiosk"
            done 3< "$work/kiosks"
            ;;
        *) echo "Unknown target: $target" >&2; exit 2 ;;
    esac
done
