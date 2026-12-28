#!/bin/sh
# Installs or upgrades Habitboard behind a home screen that follows docs/display-contract.md.
# deploy.sh runs this on the server, inside the unpacked bundle.
# Usage: behind-home-screen.sh PORT [SETTING=VALUE...]   PORT is for a new install without a home screen.
set -eu

route=${INSTALL_APP_ROUTE:-/usr/local/bin/install-app-route}
port=${1:?Usage: behind-home-screen.sh PORT [SETTING=VALUE...]}
shift
cd "$(dirname "$0")/.."
for setting in "$@"; do
    shift
    set -- "$@" --set "$setting"
done

if [ ! -x "$route" ]; then
    # Displays may already use the address the board has now.
    [ -f "$HOME/.config/habitboard/config.yaml" ] || set -- "$@" --port "$port"
    sh install.sh "$@"
    echo "Warning: the home screen is not on this server yet, because $route is missing." >&2
    echo "The board keeps its address and has no route. Deploy again once the home screen is there." >&2
    exit 0
fi

# The board must answer on its own port before the route can be installed.
[ -f "$HOME/.config/habitboard/config.yaml" ] || set -- "$@" --port 8200
sh install.sh "$@" --set host=127.0.0.1 --set port=8200
"$route" habits deploy/caddy/habits.caddy || {
    echo "The board runs on 127.0.0.1:8200, but its new route was refused. The one from before is still used." >&2
    exit 1
}
echo "The home screen shows the board at /habits/."
