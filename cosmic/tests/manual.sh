#!/bin/bash
# Exercise a complete CLI cycle without changing the real launchers.
set -euo pipefail
cd "$(dirname "$0")/.."
home=$(mktemp -d)
trap 'rm -rf -- "$home"' EXIT
export HOME="$home"
mkdir -p "$HOME/.local/share/applications"
./desktop-appearance-manager scan
file="$HOME/.local/share/applications/test.Quick.desktop"
printf '[Desktop Entry]\nType=Application\nName=Demo\nExec=electron /opt/demo %%U\n' >"$file"
cp "$file" "$home/before"
./desktop-appearance-manager scan
grep -q 'XCURSOR_SIZE=24' "$file"
./desktop-appearance-manager apply test.Quick --mode wayland
grep -q -- '--ozone-platform=wayland' "$file"
./desktop-appearance-manager undo test.Quick
cmp "$file" "$home/before"
./desktop-appearance-manager scan
cmp "$file" "$home/before"
