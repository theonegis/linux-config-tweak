#!/usr/bin/env bash
set -euo pipefail

if [[ ${XDG_CURRENT_DESKTOP:-} != umbriel ]]; then
    echo "Run this from an active Umbriel session." >&2
    exit 1
fi

source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
config_dir=${XDG_CONFIG_HOME:-"$HOME/.config"}
data_dir=${XDG_DATA_HOME:-"$HOME/.local/share"}
plugin_id=linux-config-tweak/input-mode
plugin_dir="$data_dir/noctalia/plugins/input-mode"

fcitx5-remote --check -n >/dev/null
/usr/bin/python3 -c 'import dbus'
luciole --version
noctalia msg config-get osd.enabled >/dev/null

install -Dm644 -t "$plugin_dir" "$source_dir/noctalia/plugins/input-mode/"*
noctalia msg plugins enable "$plugin_id"
# Local plugin exports finish asynchronously after the enable command returns.
for attempt in {1..20}; do
    if result=$(noctalia msg config-set widget.input-mode.type "'$plugin_id:label'" 2>&1); then
        break
    fi
    if [[ $attempt == 20 || $result != *"unrecognized widget type"* ]]; then
        echo "$result" >&2
        exit 1
    fi
    sleep 0.25
done
bar_end=$(noctalia msg config-get bar.default.end)
if [[ $bar_end != *"'input-mode'"* ]]; then
    if [[ $bar_end == '[]' || $bar_end == '[ ]' ]]; then
        bar_end="[ 'input-mode' ]"
    else
        bar_end="[ 'input-mode', ${bar_end#\[}"
    fi
    noctalia msg config-set bar.default.end "$bar_end"
fi
noctalia msg config-set osd.kinds.keyboard_layout false
# Keep Fcitx's tray menu in the drawer when it was the only pinned item.
if [[ $(noctalia msg config-get widget.tray.drawer) == true &&
      $(noctalia msg config-get widget.tray.pinned) == "[ 'fcitx5' ]" ]]; then
    noctalia msg config-set widget.tray.pinned '[]'
fi

/usr/bin/python3 "$source_dir/configure-fcitx5.py"

xdg-mime default dev.noctalia.luciole.desktop inode/directory
install -Dm644 "$source_dir/xdg-desktop-portal/umbriel-portals.conf" \
    "$config_dir/xdg-desktop-portal/umbriel-portals.conf"
install -Dm644 "$source_dir/dbus-1/services/org.freedesktop.FileManager1.service" \
    "$data_dir/dbus-1/services/org.freedesktop.FileManager1.service"
systemctl --user restart xdg-desktop-portal.service
