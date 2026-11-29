#!/usr/bin/env bash
set -euo pipefail

config_dir=${XDG_CONFIG_HOME:-$HOME/.config}
picker="$config_dir/hypr/window-thumbnails.qml"

case ${1:-} in
    '') action=open ;;
    --prepare) action=prepare ;;
    --next) action=next ;;
    --previous) action=previous ;;
    --confirm) action=confirm ;;
    --close) action=close ;;
    *) exit 2 ;;
esac

# Serialize startup and key events, including Tab release during a cold start.
exec 9>"${XDG_RUNTIME_DIR:?}/window-thumbnails-${HYPRLAND_INSTANCE_SIGNATURE:-default}.lock"
flock -w 2 9
if qs ipc --path "$picker" call windows "$action" >/dev/null 2>&1; then
    exit 0
fi
case $action in
    confirm|close) exit 0 ;;
esac

# Shared-memory capture works with this session's Hyprland renderer.
FONTCONFIG_FILE="$config_dir/hypr/window-thumbnails-fonts.conf" QS_DISABLE_DMABUF=1 \
    qs --daemonize --no-duplicate --path "$picker" 9>&-
for attempt in {1..40}; do
    if qs ipc --path "$picker" call windows "$action" >/dev/null 2>&1; then
        exit 0
    fi
    sleep 0.05
done
exit 1
