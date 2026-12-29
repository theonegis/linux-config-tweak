#!/bin/bash
set -eu
base=$(dirname "$(realpath "$0")")
dir="$HOME/.local/lib/wps-fcitx5"
desktop="$HOME/.config/autostart/org.fcitx.Fcitx5.desktop"
service="$HOME/.local/share/dbus-1/services/org.fcitx.Fcitx5.service"
if [[ $1 == --remove ]]; then
    if grep -Fxq "Exec=$dir/fcitx5-wps" "$service"; then
        rm "$service"
    fi
    if grep -Fxq "Exec=$dir/fcitx5-wps" "$desktop"; then
        sed -i "s|^Exec=$dir/fcitx5-wps$|Exec=/usr/bin/fcitx5|" "$desktop"
    fi
    rm -f "$dir/fcitx5-wps" "$dir/libclassicui.so"
    exit
fi
test "$(dpkg-query -W -f='${Version}' fcitx5-modules)" = 5.1.19-1
test -f "$1"
grep -Fxq 'Exec=/usr/bin/fcitx5' "$desktop" || grep -Fxq "Exec=$dir/fcitx5-wps" "$desktop"
[[ ! -e $service ]] || grep -Fxq "Exec=$dir/fcitx5-wps" "$service"
mkdir -p "$dir" "$(dirname "$service")"
[[ -f $dir/autostart.orig ]] || cp -p "$desktop" "$dir/autostart.orig"
install -m644 "$1" "$dir/libclassicui.so.new"
mv "$dir/libclassicui.so.new" "$dir/libclassicui.so"
install -m755 "$base/fcitx5-wps" "$dir/fcitx5-wps"
sed "s|^Exec=/usr/bin/fcitx5$|Exec=$dir/fcitx5-wps|" /usr/share/dbus-1/services/org.fcitx.Fcitx5.service >"$service"
sed -i "s|^Exec=/usr/bin/fcitx5$|Exec=$dir/fcitx5-wps|" "$desktop"
