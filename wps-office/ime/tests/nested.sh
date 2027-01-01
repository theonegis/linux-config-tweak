#!/bin/bash
# A private X11 display and session bus. Do not connect to an existing Fcitx.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${1:-} != inner ]]; then
    unset WAYLAND_DISPLAY WAYLAND_SOCKET X_PRIVILEGED_WAYLAND_SOCKET COSMIC_SESSION_SOCK DBUS_SESSION_BUS_ADDRESS DISPLAY XAUTHORITY
    export HOME="$(mktemp -d /tmp/wps-candidates-XXXXXXXX)"
    trap 'rm -rf -- "$HOME"' EXIT
    export XDG_CONFIG_HOME="$HOME/.config" XDG_CACHE_HOME="$HOME/.cache" XDG_DATA_HOME="$HOME/.local/share" XDG_RUNTIME_DIR="$HOME/run" XDG_STATE_HOME="$HOME/.local/state"
    mkdir -m700 "$XDG_RUNTIME_DIR"
    xvfb-run -a -s '-screen 0 1440x900x24' dbus-run-session -- bash ime/tests/nested.sh inner
    exit
fi
[[ "$HOME" == /tmp/wps-candidates-* && "$XDG_CONFIG_HOME" == "$HOME/.config" ]]
out="$PWD/build/p2"
mkdir -p "$HOME/.config/autostart" "$XDG_CONFIG_HOME/fcitx5/conf" "$out"
echo Exec=/usr/bin/fcitx5 > "$HOME/.config/autostart/org.fcitx.Fcitx5.desktop"
./ime/install.sh
cat > "$XDG_CONFIG_HOME/fcitx5/profile" <<'CFG'
[Groups/0]
Name=Default
Default Layout=us
DefaultIM=wowtype
[Groups/0/Items/0]
Name=keyboard-us
[Groups/0/Items/1]
Name=wowtype
[GroupOrder]
0=Default
CFG
"$HOME/.local/lib/wps-fcitx5/fcitx5-wps" -D --disable=wayland,waylandim,xim,notifications,notificationitem > "$out/fcitx.log" 2>&1 & fc=$!
trap 'kill "$fc" 2>/dev/null || true' EXIT
sleep 5
grep 'Loaded addon wpscandidate' "$out/fcitx.log"
/usr/bin/python3 ime/tests/candidates.py
kill -0 "$fc"
