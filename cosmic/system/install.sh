#!/bin/bash
# Run manually with administrator privileges on the affected machine only.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
[[ $EUID == 0 ]] || { echo '请使用 sudo ./system/install.sh'; exit 1; }
[[ -d /sys/bus/i2c/devices/i2c-GXTP7863:00 && -d /etc/fwupd ]] || { echo '没有找到 GXTP7863 或 fwupd'; exit 1; }
install -d -m755 -o root -g root /usr/local/lib/desktop-appearance-manager
install -m644 -o root -g root goodixtp.py /usr/local/lib/desktop-appearance-manager/
install -m644 -o root -g root dam-goodixtp.{service,path,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dam-goodixtp.{service,path,timer}
systemctl start dam-goodixtp.service
