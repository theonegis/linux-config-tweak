#!/bin/sh
set -eu

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$(/usr/bin/umbriel --version)" != 'umbriel 0.1.0 (a5acdbc91027)' ]; then
    printf '%s\n' 'This patch requires system Umbriel a5acdbc91027.' >&2
    exit 1
fi

build_dir=
deploy_dir=
trap 'if [ -n "$build_dir" ]; then rm -rf -- "$build_dir"; fi; if [ -n "$deploy_dir" ]; then rm -rf -- "$deploy_dir"; fi' EXIT
trap 'exit 1' HUP INT TERM

if [ "$#" -eq 0 ]; then
    build_dir=$(mktemp -d)
    archive="$build_dir/source.tar.gz"
    curl -fLsS --retry 2 --max-time 90 \
        https://codeload.github.com/noctalia-dev/umbriel/tar.gz/a5acdbc91027 -o "$archive"
    printf '%s  %s\n' 'a6851c72d7ee2a9b213a4aabce3aebd3cd5e51960a0579c50029b7e25ea885b9' "$archive" | sha256sum -c -
    mkdir "$build_dir/source"
    tar -xzf "$archive" --strip-components=1 -C "$build_dir/source"
    patch -p1 -d "$build_dir/source" -i "$source_dir/minimize-animation.patch"
    meson setup "$build_dir/build" "$build_dir/source" --prefix=/usr \
        --buildtype=release -Doptimization=2 -Db_ndebug=true -Dtests=disabled -Dharness=disabled
    CCACHE_DISABLE=1 meson compile -C "$build_dir/build" -j "${UMBRIEL_BUILD_JOBS:-6}"
    binary="$build_dir/build/umbriel"
elif [ "$#" -eq 2 ] && [ "$1" = --binary ]; then
    binary=$2
else
    printf '%s\n' 'Usage: install.sh [--binary /path/to/tested/umbriel]' >&2
    exit 2
fi

if [ "$("$binary" --version)" != 'umbriel 0.1.0 (a5acdbc91027-minimize)' ]; then
    printf '%s\n' 'The executable is not the expected custom Umbriel build.' >&2
    exit 1
fi

install_dir="$HOME/.local/libexec/umbriel-minimize"
drop_in="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/umbriel.service.d/50-minimize-animation.conf"
install -d "$install_dir"
deploy_dir=$(mktemp -d "$install_dir/.install.XXXXXX")
install -m 755 "$binary" "$deploy_dir/umbriel"
install -m 755 "$source_dir/start" "$deploy_dir/start"
mv -f -- "$deploy_dir/umbriel" "$deploy_dir/start" "$install_dir/"
install -Dm644 "$source_dir/50-minimize-animation.conf" "$drop_in"
systemctl --user daemon-reload
printf '%s\n' 'Custom Umbriel installed for the next login.'
