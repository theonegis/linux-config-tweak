#!/bin/sh
set -eu

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mode=${1:-install}
case "$mode" in
    install|--test) ;;
    *) printf '%s\n' 'Usage: install.sh [--test]' >&2; exit 2 ;;
esac

build_dir=$(mktemp -d)
deploy_dir=
trap 'rm -rf -- "$build_dir"; if [ -n "$deploy_dir" ]; then rm -rf -- "$deploy_dir"; fi' EXIT
trap 'exit 1' HUP INT TERM

swipe_packages='wlroots-0.20 wayland-server'
pkg-config --atleast-version=1.27 libinput
# shellcheck disable=SC2086
${CC:-cc} -std=gnu17 -Wall -Wextra -Werror -D_GNU_SOURCE -O2 -fPIC -shared -Wl,-z,defs \
    $(pkg-config --cflags libinput) "$source_dir/drag.c" \
    -o "$build_dir/umbriel-drag.so" $(pkg-config --libs libinput) -ldl

# pkg-config emits separate command-line arguments for the compiler.
# shellcheck disable=SC2086
${CC:-cc} -std=gnu17 -Wall -Wextra -Werror -D_GNU_SOURCE -DWLR_USE_UNSTABLE -O2 -fPIC -shared -Wl,-z,defs \
    $(pkg-config --cflags $swipe_packages) "$source_dir/preload.c" "$source_dir/ipc.c" \
    -o "$build_dir/umbriel-gestures.so" $(pkg-config --libs $swipe_packages) -ldl -lm

if [ "$mode" = --test ]; then
    # shellcheck disable=SC2086
    ${CC:-cc} -std=gnu17 -Wall -Wextra -Werror -D_GNU_SOURCE -DWLR_USE_UNSTABLE \
        $(pkg-config --cflags $swipe_packages) "$source_dir/test-preload.c" \
        -o "$build_dir/test-preload" $(pkg-config --libs $swipe_packages)
    ulimit -c 0
    UMBRIEL_SOCKET="$build_dir/umbriel.sock" UMBRIEL_GESTURE_PRELOAD=1 \
        LD_PRELOAD="$build_dir/umbriel-drag.so:$build_dir/umbriel-gestures.so" "$build_dir/test-preload"
    exit
fi

install_dir="$HOME/.local/libexec/umbriel-gestures"
drop_in="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/umbriel.service.d/40-touchpad-gestures.conf"
install -d -- "$install_dir"
deploy_dir=$(mktemp -d "$install_dir/.install.XXXXXX")
install -m 755 "$source_dir/start" "$build_dir/umbriel-drag.so" "$build_dir/umbriel-gestures.so" "$deploy_dir/"
mv -f -- "$deploy_dir/umbriel-drag.so" "$deploy_dir/umbriel-gestures.so" "$deploy_dir/start" "$install_dir/"
install -Dm644 "$source_dir/40-touchpad-gestures.conf" "$drop_in"
systemctl --user daemon-reload
printf '%s\n' 'Umbriel gestures installed for the next session.'
