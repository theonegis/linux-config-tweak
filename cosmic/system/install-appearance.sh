#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
[[ $EUID == 0 && $(id -u tanzhenyu) == 1000 ]]
base=/usr/local/lib/desktop-appearance-manager
store=/var/lib/dam-appearance
install -d -o root -g root -m755 "$base" "$store"
install -o root -g root -m644 manual.py greeter.py ../policy/{51-inter-display-oppo.conf,system.sources} "$base/"
install -d -o root -g root -m755 "$base/greeter-icons"
install -o root -g root -m644 greeter-icons/{LICENSE,*-symbolic.svg} "$base/greeter-icons/"
install -o root -g root -m644 dam-greeter.* /etc/systemd/system/
if [[ ! -f "$store/avatar.png" ]]; then
 install -o root -g root -m600 /var/lib/AccountsService/icons/tanzhenyu "$store/avatar.png"
fi
for rel in fonts/MapleMono fonts/OPPOSans fonts/opentype/inter icons/Bibata-Modern-Ice; do
 if [[ ! -d "$store/$rel" ]]; then
  install -d -m755 "$store/$(dirname "$rel")"
  rsync -rl --safe-links "/usr/share/$rel/" "$store/$rel/"
 fi
done
for weight in Regular Medium Bold; do
  f="$store/fonts/OPPOSans/OPPOSans-$weight.ttf"
  if [[ -f "$f" && ! -L "$f" ]]; then chmod 0644 "$f"; fi
done
for name in Colloid Colloid-Light Colloid-Dark; do
 if [[ ! -d "$store/$name" ]]; then
  rsync -rl --safe-links --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r "/var/lib/cosmic-greeter/.local/share/icons/$name/" "$store/$name/"
 fi
done
if [[ ! -d "$store/before" ]]; then
 install -d -m700 "$store/before"
 cp -a /var/lib/cosmic-greeter/.config/cosmic /etc/fonts/conf.d/51-inter-display-oppo.conf "$store/before/"
fi
systemctl daemon-reload
systemctl enable --now dam-greeter.path dam-greeter.timer
systemctl start dam-greeter.service
