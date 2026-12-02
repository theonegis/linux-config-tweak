#!/usr/bin/env bash
set -euo pipefail

repo=https://github.com/jitOffice/jitword-sdk.git
revision=7c9c3ea00029e84156b087c502ea9d21e8be5e17
source_dir=$(dirname "$(realpath "$0")")
data_dir="$HOME/.local/share/jitword-local"
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

if (( $# > 1 )); then
  printf '用法：%s [JitWord SDK 本地 Git 仓库]\n' "$0" >&2
  exit 2
fi
if (( EUID == 0 )); then
  printf '请从使用此应用的普通账户运行安装脚本。\n' >&2
  exit 2
fi

stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
if (( $# == 0 )); then
  sdk="$stage/sdk"
  git init --quiet "$sdk"
  git -C "$sdk" fetch --quiet --depth=1 "$repo" "$revision"
else
  sdk=$1
fi
git -C "$sdk" archive "$revision" cdn LICENSE readme.md | tar -x -C "$stage"

install -d -m 0755 "$data_dir" "$data_dir/web" "$config_dir" "$desktop_dir"
install -m 0644 "$source_dir/server.py" "$data_dir/server.py"
install -m 0755 "$source_dir/launch.sh" "$data_dir/launch.sh"
install -m 0644 "$source_dir"/web/* "$data_dir/web/"
install -m 0644 "$stage/LICENSE" "$data_dir/SDK-LICENSE"
install -m 0644 "$stage/readme.md" "$data_dir/SDK-README.md"
cp -a "$stage/cdn" "$data_dir/"
install -m 0644 "$source_dir/jitword-local.service" "$config_dir/jitword-local.service"

# Escape the desktop entry Exec argument and Icon value separately.
exec_path=$(printf '%s' "$data_dir/launch.sh" | sed 's/[\\`"$]/\\\\&/g; s/%/%%/g')
icon_path=$(printf '%s' "$data_dir/web/icon-192.png" | sed 's/\\/\\\\/g')
desktop_file="$desktop_dir/jitword-local.desktop"
cat > "$desktop_file" <<DESKTOP
[Desktop Entry]
Type=Application
Name=JitWord 本地文档
GenericName=文档编辑器
Comment=在本机编辑和保存文档
Exec="$exec_path"
Icon=$icon_path
Terminal=false
Categories=Office;WordProcessor;
StartupWMClass=jitword-local
DESKTOP

if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$desktop_file"
fi

systemctl --user daemon-reload
systemctl --user enable jitword-local.service
systemctl --user restart jitword-local.service
if [[ $(loginctl show-user "$(id -un)" --property=Linger --value) != yes ]]; then
  loginctl enable-linger "$(id -un)"
fi
printf 'JitWord 已安装，本机入口为 http://127.0.0.1:1234/\n'
