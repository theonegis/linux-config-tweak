#!/bin/bash
set -eu
base=$(dirname "$(realpath "$0")")
dir="$HOME/.local/lib/wps-fcitx5"
desktop="$HOME/.config/autostart/org.fcitx.Fcitx5.desktop"
service="$HOME/.local/share/dbus-1/services/org.fcitx.Fcitx5.service"
if [[ ${1:-} == --remove ]]; then
    if grep -Fxq "Exec=$dir/fcitx5-wps" "$service"; then
        rm "$service"
    fi
    if grep -Fxq "Exec=$dir/fcitx5-wps" "$desktop"; then
        sed -i "s|^Exec=$dir/fcitx5-wps$|Exec=/usr/bin/fcitx5|" "$desktop"
    fi
    if [[ -f "$dir/integration.conf" ]]; then
        while IFS='=' read -r kind unit; do
            [[ $kind == unit && $unit =~ ^[a-zA-Z0-9][a-zA-Z0-9@_-]+$ ]] || continue
            if systemctl --user cat "$unit.service" >/dev/null 2>&1; then
                systemctl --user disable --now "$unit".{path,timer}
                systemctl --user stop "$unit.service"
            fi
        done < "$dir/integration.conf"
    fi
    for subdir in "$dir"/candidates/*; do
        [[ -d "$subdir" && ! -L "$subdir" ]] || continue
        rm -f "$subdir/libwpscandidate.so" "$subdir/share/fcitx5/addon/wpscandidate.conf" "$subdir/sha256"
    done
    rm -f "$dir"/{candidates/ready.json,fcitx5-wps,wpscandidate.conf,candidates.cpp,build-candidates}
    exit
fi
version=$(dpkg-query -W -f='${Version}' fcitx5-modules)
target="$dir/candidates/${version//:/_}"
grep -Fxq 'Exec=/usr/bin/fcitx5' "$desktop" || grep -Fxq "Exec=$dir/fcitx5-wps" "$desktop"
[[ ! -e $service ]] || grep -Fxq "Exec=$dir/fcitx5-wps" "$service"
mkdir -p "$dir" "$(dirname "$service")"
[[ -f $dir/autostart.orig ]] || cp -p "$desktop" "$dir/autostart.orig"
mkdir -p "$target/share/fcitx5/addon"
"$base/build-candidates" "$target/libwpscandidate.so.new"
mv "$target/libwpscandidate.so.new" "$target/libwpscandidate.so"
install -m644 "$base/wpscandidate.conf" "$target/share/fcitx5/addon/"
(cd "$target" && sha256sum libwpscandidate.so share/fcitx5/addon/wpscandidate.conf >sha256.new && mv sha256.new sha256)
install -m755 "$base/build-candidates" "$dir/"
install -m644 "$base"/{candidates.cpp,wpscandidate.conf} "$dir/"
install -m755 "$base/fcitx5-wps" "$dir/fcitx5-wps"
sed "s|^Exec=/usr/bin/fcitx5$|Exec=$dir/fcitx5-wps|" /usr/share/dbus-1/services/org.fcitx.Fcitx5.service >"$service"
sed -i "s|^Exec=/usr/bin/fcitx5$|Exec=$dir/fcitx5-wps|" "$desktop"
