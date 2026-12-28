#!/bin/sh
# Installs, upgrades or removes the Habitboard server for the current user.
#
#   install.sh [--version v1.2.3] [--port 8080] [--set name=value]...
#   install.sh --uninstall
#
# It runs as your own user, without root. Your household's data and settings are kept when you
# upgrade or uninstall. See docs/installation.md.
set -eu

repo=https://github.com/christinaminh/habitboard
home=$HOME/.local/share/habitboard
config=$HOME/.config/habitboard/config.yaml
unit=$HOME/.config/systemd/user/habitboard.service
command=$HOME/.local/bin/habitboard
old='' new='' work='' saved='' switched='' settings=''

say() { printf '%s\n' "$*"; }
fail() { printf 'Habitboard: %s\n' "$*" >&2; exit 1; }

# Everything is in functions, so that a download that stops half way runs nothing.
main() {
    version='' port='' uninstall='' changes=''
    while [ $# -gt 0 ]; do
        case $1 in
            --version) version=${2:?--version needs a value}; shift 2 ;;
            --port) port=${2:?--port needs a value}; shift 2 ;;
            --set)
                case ${2:-} in [a-z]*=*) ;; *) fail "--set needs a setting, such as host=127.0.0.1" ;; esac
                changes="$changes$2
"
                shift 2 ;;
            --uninstall) uninstall=1; shift ;;
            *) fail "unknown option: $1" ;;
        esac
    done
    case $port in *[!0-9]*) fail "--port must be a number" ;; esac
    umask 077 # Backups and settings are private.
    check_system
    if [ -n "$uninstall" ]; then uninstall; return; fi

    trap 'finish $?' EXIT
    trap 'exit 1' HUP INT TERM
    check_python
    get_files "$version"
    build
    write_settings "$port"
    [ -z "$changes" ] || change_settings "$changes"
    write_service
    switch
    port=$(setting port)
    if [ "$(setting host)" = 127.0.0.1 ]; then
        say "" "Habitboard $(cat "$new/VERSION") is running, for this computer only: http://127.0.0.1:$port"
        return
    fi
    address=$(hostname -I 2>/dev/null | cut -d ' ' -f 1)
    say "" "Habitboard $(cat "$new/VERSION") is running. On a phone, tablet or computer at home, open:" \
        "  http://$(uname -n).local:$port" "${address:+  http://$address:$port}"
}

check_system() {
    [ "$(id -u)" -ne 0 ] || fail "run this as your normal user, not as root"
    [ "$(uname -s)" = Linux ] || fail "the server needs Linux"
    # Over SSH or in a script this may be missing.
    XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
    export XDG_RUNTIME_DIR
    systemctl --user show-environment >/dev/null 2>&1 ||
        fail "cannot reach your user's systemd. Log in directly or over SSH, not with su or sudo"
}

check_python() {
    command -v python3 >/dev/null || fail "Python is missing. Run: sudo apt install python3 python3-venv"
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
        fail "Python 3.11 or newer is needed, and this is $(python3 --version)"
    python3 -c 'import ensurepip, venv' 2>/dev/null && return
    command -v apt-get >/dev/null || fail "Python's venv module is missing"
    say "Python's venv module is missing. Installing it needs your password:"
    sudo apt-get install -y python3-venv || fail "could not install python3-venv"
}

# Use the files next to this script, or download a release.
get_files() {
    here=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || here=''
    if [ -f "$here/VERSION" ] && [ -f "$here/requirements.txt" ]; then
        [ -z "$1" ] || fail "--version only works with the downloaded script"
        files=$here
        return
    fi
    command -v curl >/dev/null || fail "curl is missing. Run: sudo apt install curl"
    if [ -n "$1" ]; then from=$repo/releases/download/$1; else from=$repo/releases/latest/download; fi
    from=${HABITBOARD_DOWNLOAD:-$from}
    work=$(mktemp -d)
    say "Downloading from $from"
    for name in habitboard.tar.gz habitboard.tar.gz.sha256; do
        curl -fsSL --retry 3 -o "$work/$name" "$from/$name" || fail "could not download $from/$name"
    done
    (cd "$work" && sha256sum -c --quiet habitboard.tar.gz.sha256) || fail "the download is damaged"
    tar -xzf "$work/habitboard.tar.gz" -C "$work"
    files=$work/habitboard
}

# Prepare the new version next to the running one, which is not touched yet.
build() {
    mkdir -p "$home/versions"
    [ ! -L "$home/current" ] || old=$(readlink -f "$home/current")
    name=$(cat "$files/VERSION")
    new=$(mktemp -d "$home/versions/$name.XXXXXX")
    say "Installing Habitboard $name"
    python3 -m venv "$new"
    "$new/bin/python" -m pip install -q --disable-pip-version-check --only-binary :all: \
        --require-hashes -r "$files/requirements.txt"
    "$new/bin/python" -m pip install -q --disable-pip-version-check --no-deps "$files"/*.whl
    cp "$files/VERSION" "$files/install.sh" "$new/"
    chmod 755 "$new/install.sh"
}

write_settings() {
    if [ -f "$config" ]; then
        [ -z "$1" ] || [ "$1" = "$(setting port)" ] ||
            fail "to change the port, edit $config and run: systemctl --user restart habitboard"
        return
    fi
    port=${1:-8080}
    python3 - "$port" <<'EOF' || fail "port $port is taken by another program. Choose one with --port"
import socket, sys
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(sys.argv[1])))
    except (OSError, OverflowError):
        sys.exit(1)
EOF
    mkdir -p "$(dirname "$config")" "$home/data"
    cat > "$config" <<EOF
# Habitboard server settings. After a change, run: systemctl --user restart habitboard
# Every setting is explained in $repo/blob/main/config.example.yaml

# 0.0.0.0 lets every device on your home network connect. Never expose it to the internet.
host: 0.0.0.0
port: $port
data_dir: "$home/data"

# How many daily backups to keep in data_dir/backups.
backup_keep: 30
EOF
}

# Change lines in the settings, and keep everything else. They count from the next start.
change_settings() {
    settings=$config.before-change
    cp "$config" "$settings"
    printf '%s' "$1" | "$new/bin/python" -c '
import json, re, sys
from pathlib import Path
import yaml
from habitboard.config import ConfigError, load_config
file, copy = Path(sys.argv[1]), Path(sys.argv[2])
text = file.read_text("utf-8")
for change in sys.stdin.read().splitlines():
    name, value = change.split("=", 1)
    plain = isinstance(yaml.safe_load(value), (bool, int))
    line = f"{name}: {value if plain else json.dumps(value)}"
    text, found = re.subn(rf"(?m)^{re.escape(name)}:.*$", lambda _: line, text)
    if not found:
        text = text.rstrip("\n") + f"\n{line}\n"
copy.with_suffix(".new").write_text(text, "utf-8")
try:
    load_config(copy.with_suffix(".new"), env={})
except ConfigError as error:
    sys.exit(f"Habitboard: {error}")
finally:
    copy.with_suffix(".new").unlink()
file.write_text(text, "utf-8")
' "$config" "$settings" || fail "the settings were not changed"
}

setting() {
    "$new/bin/python" -c 'import sys; from pathlib import Path; from habitboard.config import load_config
print(getattr(load_config(Path(sys.argv[1])), sys.argv[2]))' "$config" "$1"
}

write_service() {
    mkdir -p "$(dirname "$unit")" "$(dirname "$command")"
    cat > "$unit" <<'EOF'
[Unit]
Description=Habitboard
StartLimitIntervalSec=0

[Service]
ExecStart=%h/.local/share/habitboard/current/bin/python -m habitboard --config %h/.config/habitboard/config.yaml
Restart=always
RestartSec=3
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=default.target
EOF
    cat > "$command" <<'EOF'
#!/bin/sh
exec "$HOME/.local/share/habitboard/current/bin/python" -m habitboard \
    --config "$HOME/.config/habitboard/config.yaml" "$@"
EOF
    chmod 755 "$command"
    systemctl --user daemon-reload
    systemctl --user enable -q habitboard
    # Without this, the server would only run while you are logged in.
    if [ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)" != yes ]; then
        loginctl enable-linger 2>/dev/null || sudo loginctl enable-linger "$(id -un)" ||
            fail "could not let the server start with the computer"
    fi
}

switch() {
    database=$(setting database_path)
    systemctl --user stop habitboard
    switched=1
    if [ -f "$database" ]; then
        # Used if the new version does not start, because it may have changed the database.
        saved=$database.before-upgrade
        "$new/bin/python" - "$database" "$saved" <<'EOF'
import sys
from pathlib import Path
from habitboard.storage.database import Database
Database(Path(sys.argv[1])).copy_to(Path(sys.argv[2]))
EOF
    fi
    point_to "$new"
    systemctl --user start habitboard
    is_healthy || fail "the new version did not start"
    switched=''
    for folder in "$home"/versions/*; do
        [ "$folder" = "$new" ] || rm -rf "$folder"
    done
}

point_to() {
    ln -sfn "$1" "$home/current.new"
    mv -Tf "$home/current.new" "$home/current"
}

is_healthy() {
    "$new/bin/python" - "$(setting port)" <<'EOF'
import sys, time, urllib.request
for _ in range(60):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/api/v1/health", timeout=2):
            sys.exit(0)
    except OSError:
        time.sleep(0.5)
sys.exit(1)
EOF
}

# Clean up, and go back to the old version if the new one failed.
finish() {
    trap - EXIT
    if [ "$1" -ne 0 ] && [ -n "$new" ]; then
        if [ -n "$switched" ]; then
            journalctl --user-unit habitboard -n 15 --no-pager -o cat >&2 2>/dev/null || true
            systemctl --user stop habitboard || true
        fi
        [ -z "$settings" ] || cat "$settings" > "$config"
        if [ -z "$old" ]; then
            systemctl --user disable -q habitboard 2>/dev/null || true
            rm -f "$home/current" "$unit" "$command"
            systemctl --user daemon-reload || true
        elif [ -n "$switched" ]; then
            if [ -n "$saved" ] && [ -f "$saved" ]; then
                rm -f "$database-wal" "$database-shm"
                cp "$saved" "$database.partial" && mv "$database.partial" "$database"
            fi
            point_to "$old"
            systemctl --user start habitboard || true
            say "The version from before is running again, with its data." >&2
        fi
        rm -rf "$new"
    fi
    [ -z "$settings" ] || rm -f "$settings"
    [ -z "$work" ] || rm -rf "$work"
    exit "$1"
}

uninstall() {
    systemctl --user disable -q --now habitboard 2>/dev/null || true
    rm -f "$unit" "$command" "$home/current"
    rm -rf "$home/versions"
    systemctl --user daemon-reload
    say "Habitboard is removed. Your household's data and settings are still here:" \
        "  $home/data" "  $config" "Delete them yourself if you no longer want them."
}

main "$@"
