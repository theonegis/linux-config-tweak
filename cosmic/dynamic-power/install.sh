#!/bin/sh
set -eu
cd "$(dirname "$0")"
service=cosmic-dynamic-power.service
lib="$HOME/.local/lib/cosmic-dynamic-power"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
original="$lib/original-profile"
profile() {
    /usr/bin/python3 -I dynamic_power.py "$@"
}

case "${1:-install}" in
    install)
        systemctl --user is-active --quiet graphical-session.target
        if [ ! -e "$original" ]; then
            if [ -e "$units/$service" ] || [ -e "$lib/dynamic_power.py" ]; then
                echo "Refusing to overwrite an unmanaged installation." >&2
                exit 1
            fi
            current=$(profile profile)
            case "$current" in
                balanced|performance) ;;
                *) echo "Manual profile $current retained. Select Balanced before installing." >&2; exit 1 ;;
            esac
            install -d "$lib" "$units"
            printf '%s\n' "$current" > "$original"
            if [ "$current" = performance ]; then
                profile balanced
            fi
        fi
        install -m 0644 dynamic_power.py "$lib/"
        install -m 0644 "$service" "$units/"
        systemctl --user daemon-reload
        systemctl --user enable "$service"
        systemctl --user restart "$service"
        systemctl --user is-active "$service"
        ;;
    uninstall)
        [ -f "$original" ] || exit 0
        if [ -e "$units/$service" ]; then
            systemctl --user disable --now "$service"
        fi
        profile "$(cat "$original")"
        rm -f "$units/$service" "$lib/dynamic_power.py" "$original"
        rmdir "$lib" 2>/dev/null || true
        systemctl --user daemon-reload
        ;;
    *) echo "Usage: $0 [install|uninstall]" >&2; exit 1 ;;
esac
