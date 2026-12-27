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

[ $# -gt 0 ] || set -- server
for target in "$@"; do
    case $target in
        server)
            echo "Server: $SERVER"
            run_on "$SERVER" "sh install.sh --port $(quote "$PORT") </dev/null"
            ;;
        kiosks)
            printf '%s\n' "$KIOSKS" > "$work/kiosks"
            while IFS='|' read -r host name url <&3; do
                host=$(trim "$host")
                [ -n "$host" ] || continue
                echo "Kiosk: $host"
                run_on "$host" "sh helpers/pi/kiosk/install-kiosk.sh --name $(quote "$(trim "$name")") \
                    --url $(quote "$(trim "$url")") </dev/null; systemctl --user try-restart habitboard-kiosk"
            done 3< "$work/kiosks"
            ;;
        *) echo "Unknown target: $target" >&2; exit 2 ;;
    esac
done
