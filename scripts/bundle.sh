#!/bin/sh
# Packs the last commit into habitboard.tar.gz, which install.sh installs.
# Usage: scripts/bundle.sh FOLDER
set -eu

out=${1:?Usage: scripts/bundle.sh FOLDER}
mkdir -p "$out"
out=$(cd "$out" && pwd)
cd "$(dirname "$0")/.."
uv=${UV:-uv}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/source" "$work/habitboard"

if version=$(git describe --tags --match 'v*' 2>/dev/null); then
    version=${version#v}
else
    version=0.0.0+$(git rev-parse --short HEAD)
fi
# From the commit, so that nothing uncommitted or private gets in.
git archive HEAD | tar -xf - -C "$work/source"
cd "$work/source"
"$uv" build -q --wheel -o "$work/habitboard"
"$uv" export -q --frozen --no-dev --no-emit-project --no-header -o "$work/habitboard/requirements.txt"
cp -R install.sh helpers deploy "$work/habitboard/"
rm -f "$work/habitboard/.gitignore"
printf '%s\n' "$version" > "$work/habitboard/VERSION"

cd "$out"
tar --owner=0 --group=0 --mode=u+rwX,go+rX -czf habitboard.tar.gz -C "$work" habitboard
sha256sum habitboard.tar.gz > habitboard.tar.gz.sha256
echo "Packed $version in $out/habitboard.tar.gz"
