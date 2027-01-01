#!/bin/bash
# Run against the installed WPS package but never write to the real HOME.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sh -n launch
sh -n theme/build.sh
sh -n cursor/build.sh
sh -n splash/build.sh
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" XDG_DATA_HOME="$tmp/home/.local/share"
mkdir -p "$HOME/Desktop" "$XDG_CONFIG_HOME"
printf 'XDG_DESKTOP_DIR="$HOME/Desktop"\n' >"$XDG_CONFIG_HOME/user-dirs.dirs"
entry=wps-office-prometheus.desktop
cp "/usr/share/applications/$entry" "$HOME/Desktop/$entry"
chmod +x "$HOME/Desktop/$entry"
./install.py
base=$HOME/.local/lib/wps-xwayland
cmp launch "$base/launch"
cmp theme/entry.cpp "$base/options-src/entry.cpp"
cmp theme/style.cpp "$base/options-src/style.cpp"
cmp theme/options.inc "$base/options-src/options.inc"
diff -r arc-art "$base/arc-art"
test -x "$HOME/Desktop/$entry"
grep -qF "Exec=$HOME/.local/bin/wps %F" "$HOME/Desktop/$entry"
grep -qF "Exec=$HOME/.local/bin/wps %U" "$XDG_DATA_HOME/applications/wps-office-wps.desktop"
for app in wps et wpp wpspdf; do
    test "$HOME/.local/bin/$app" -ef "$base/launch"
done
nm -D "$base/splash.so" | grep ' T xcb_map_window$'
nm -D "$base/cursor.so" | grep ' T xcb_create_cursor$'
nm -DC "$base/options.so" | grep ' T kso_qt::QDialog::exec()'
nm -D "$base/options-theme.so" | grep ' T applyOptionsTheme$'
# Helpers inheriting LD_PRELOAD must not need WPS's private Qt.
if readelf -d "$base/options.so" | grep -q 'NEEDED.*libQt'; then exit 1; fi
LD_PRELOAD="$base/options.so" LD_BIND_NOW=1 /usr/bin/true
./install.py
backups=("$HOME"/.local/state/wps-xwayland/install-*)
test "${#backups[@]}" = 1
./install.py --restore "${backups[0]}"
cmp "/usr/share/applications/$entry" "$HOME/Desktop/$entry"
test ! -L "$HOME/.local/bin/wps"
test ! -e "$base/cursor.so"
test ! -e "$base/splash.so"
test ! -e "$base/options.so"
test ! -e "$base/options-theme.so"
test ! -e "$XDG_DATA_HOME/applications/wps-office-wps.desktop"
echo 'PASS'
