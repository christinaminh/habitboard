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

# Install the Caddy snippet, if it changed. Caddy checks it first, so a mistake never stops the others.
install_snippet() {
    file=$(quote "$CADDY")
    # shellcheck disable=SC2029
    "$ssh" "$SERVER" "set -e; new=\$(mktemp); trap 'rm -f \"\$new\" \"\$new.old\"' EXIT; cat > \"\$new\"
        if cmp -s \"\$new\" $file; then echo 'Caddy: already up to date'; exit 0; fi
        [ -d \$(dirname $file) ] || { echo 'Caddy: '$file' has no folder yet. Set up Caddy first.' >&2; exit 1; }
        sudo -n true 2>/dev/null || { echo 'Caddy: this user needs sudo without a password here. See docs/embedding.md.' >&2; exit 1; }
        cp $file \"\$new.old\" 2>/dev/null || true
        sudo -n install -m 644 \"\$new\" $file
        if sudo -n caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
            sudo -n systemctl reload caddy; echo 'Caddy: updated'
        else
            if [ -f \"\$new.old\" ]; then sudo -n install -m 644 \"\$new.old\" $file; else sudo -n rm -f $file; fi
            echo 'Caddy: refused the snippet, so the one from before is back.' >&2; exit 1
        fi" < deploy/caddy/habits.caddy
}

trim() { printf '%s' "$1" | sed 's/^ *//; s/ *$//'; }

[ $# -gt 0 ] || set -- server
for target in "$@"; do
    case $target in
        server)
            echo "Server: $SERVER"
            run_on "$SERVER" "sh install.sh --port $(quote "$PORT") </dev/null"
            [ -z "${CADDY:-}" ] || install_snippet
            ;;
        kiosks)
            printf '%s\n' "$KIOSKS" > "$work/kiosks"
            while IFS='|' read -r host url <&3; do
                host=$(trim "$host")
                [ -n "$host" ] || continue
                echo "Kiosk: $host"
                run_on "$host" "sh helpers/pi/kiosk/install-kiosk.sh --url $(quote "$(trim "$url")") </dev/null; systemctl --user try-restart habitboard-kiosk"
            done 3< "$work/kiosks"
            ;;
        *) echo "Unknown target: $target" >&2; exit 2 ;;
    esac
done
