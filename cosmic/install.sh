#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
[[ $EUID != 0 ]] || { echo '请用普通用户安装'; exit 1; }
[[ $HOME =~ ^/[a-zA-Z0-9_./+-]+$ ]] || { echo '用户路径含特殊字符'; exit 1; }
bin="$HOME/.local/bin"
base="$HOME/.local/lib/desktop-appearance-manager"
cfg="$HOME/.config/desktop-appearance-manager"
units="$HOME/.config/systemd/user"
apps="$HOME/.local/share/applications"
if [[ ${1:-} == --hub-only ]]; then
    [[ -x "$base/desktop-appearance-manager" && -f "$base/dam/engine.py" ]] || { echo "请先安装 DAM"; exit 1; }
    install -m644 dam/{__main__,policy,system,widgets,hub,shortcuts}.py "$base/dam/"
    install -m755 desktop-appearance-manager "$base/"
    "$bin/dam" hub tools >/dev/null
    exit
fi
mkdir -p "$base/dam" "$cfg" "$bin" "$units" "$apps"
for cmd in dam desktop-appearance-manager; do
 if [[ -e "$bin/$cmd" || -L "$bin/$cmd" ]]; then
   [[ $(readlink -f "$bin/$cmd") == "$base/desktop-appearance-manager" ]] || { echo "$bin/$cmd 已被占用"; exit 1; }
 fi
done
install -m755 desktop-appearance-manager "$base/"
install -m644 dam/*.py "$base/dam/"
install -d -m755 "$base/bennu"
install -m644 bennu/{dot-hidden.patch,launcher,README.md} "$base/bennu/"
install -m644 profile.toml "$base/"
install -d -m755 "$base/policy"
for asset in policy/*; do
 if [[ $asset == policy/qq.conf || $asset == policy/wemeet.conf ]]; then
   python3 -B -m dam.app_fonts "$asset" > "$base/$asset"
 else
   install -m644 "$asset" "$base/policy/"
 fi
done
chmod 755 "$base/policy/terminal-build"
state="$HOME/.local/state/desktop-appearance-manager"
mkdir -p "$state/alerts" "$state/resources"
chmod 700 "$state/alerts" "$state/resources"
for name in Colloid Colloid-Light Colloid-Dark; do
 if [[ ! -e "$state/resources/$name" && -f "$HOME/.local/share/icons/$name/index.theme" ]]; then
   rsync -rlt "$HOME/.local/share/icons/$name/" "$state/resources/$name/"
 fi
done
if [[ -d "$HOME/.zim" && ! -e "$state/resources/zim" ]]; then
 rsync -rlt --exclude=.git "$HOME/.zim/" "$state/resources/zim/"
fi
./switch/build "$base/previous-window.new"
mv "$base/previous-window.new" "$base/previous-window"
memory="$HOME/.local/lib/cosmic-input-memory"
new_memory=false
if [[ ! -e "$units/cosmic-input-memory.service" && ! -L "$units/cosmic-input-memory.service" ]]; then
 new_memory=true
fi
./switch/build "$memory/focus.new" "$PWD/maintenance/scripts/cosmic-input-memory/focus.c"
mv "$memory/focus.new" "$memory/focus"
install -m755 maintenance/scripts/cosmic-input-memory/remember.py "$memory/"
install -m644 maintenance/systemd/cosmic-input-memory.service "$units/"
install -m644 units/dam-window.service units/dam-policy@*.{path,timer,service} units/dam-audit@* "$units/"
if [[ ! -e "$cfg/profile.toml" ]]; then
    install -m600 profile.toml "$cfg/"
    if [[ -f "$HOME/.local/share/icons/Colloid-Tabler/index.theme" ]]; then
        sed -i 's/^icons = "Colloid"$/icons = "Colloid-Tabler"/' "$cfg/profile.toml"
    fi
fi
if [[ ! -e "$cfg/shortcuts.ron" ]]; then install -m600 shortcuts.ron "$cfg/"; fi
# Leave any existing monitor launcher (including a user symlink) intact.
if [[ -x /usr/bin/cosmic-monitor && ! -e "$bin/cosmic-monitor" && ! -L "$bin/cosmic-monitor" ]]; then
 install -m755 maintenance/scripts/cosmic-monitor "$bin/cosmic-monitor"
fi
# Upgrade only the original save-only wrapper, including its recovery copy.
for wrapper in "$bin/cosmic-quickshot" "$base/helpers/.local/bin/cosmic-quickshot"; do
 if [[ -f "$wrapper" && ! -L "$wrapper" && $(sha256sum < "$wrapper" | cut -d' ' -f1) == 121eb8cceb51f7cf283bf42a14568081685fc032cdc69e02cad1122b06634648 ]]; then
   install -m "$(stat -c %a "$wrapper")" maintenance/scripts/cosmic-quickshot "$wrapper"
 fi
done
# Upgrade an existing desktop-repair installation only as a compatible set.
repair="$HOME/.local/lib/desktop-repair"
if [[ -d "$repair" && ! -L "$repair" ]]; then
  declare -A supported=(
    [customize.py]=793db2bfef96ba707dbf941231eca5095c435cbe5bacf80f0cf5d6b6748d418e
    [notify-build]=db816e9e376a1a02986438eb9ba11b5238c21f0e441f059b4d801db57b2b9947
    [maintain]=65b2752df0682c53595920bcc9ff629d89fdc99d4b85202dcfebf82729b83e9b
  )
  if [[ -f "$repair/maintain" && $(sha256sum < "$repair/maintain" | cut -d' ' -f1) == 59dd00895f97562c00a0f829b03bd45e621c7f66e92dc40e635946cb4ba77a73 ]]; then
    supported[maintain]=59dd00895f97562c00a0f829b03bd45e621c7f66e92dc40e635946cb4ba77a73
  fi
  for name in maintain notify-build; do
    case $name in
      maintain) previous=b13cd11e8ea8cc1979a9e814b6117cc7c21ea91e39861a66fba51761266f356b ;;
      notify-build) previous=4e6467bfbef4ad9a59643f9cae4669ae84dde39a4e5d7d872d17fa10970ee46e ;;
    esac
    if [[ -f "$repair/$name" && $(sha256sum < "$repair/$name" | cut -d' ' -f1) == "$previous" ]]; then
      supported[$name]=$previous
    fi
  done
  upgrade=true
  for f in "${!supported[@]}"; do
    if [[ -L "$repair/$f" || ! -f "$repair/$f" ]] || {
        ! cmp -s "$repair/$f" "maintenance/scripts/desktop-repair/$f" &&
        [[ $(sha256sum < "$repair/$f" | cut -d' ' -f1) != "${supported[$f]}" ]]
    }; then
      echo "保留本机 desktop-repair 脚本，需检查 $f" >&2
      upgrade=false
    fi
  done
  if "$upgrade"; then
    if [[ -f "$repair/wechat.conf" && ! -L "$repair/wechat.conf" ]]; then
      old=$(sed "s|$HOME|@HOME@|g" "$repair/wechat.conf" | sha256sum | cut -d' ' -f1)
      if [[ $old == 932abebd9fc98526bf8beb038519fdfe6589b9631ad51dcfc96a8bb8deda4255 ]] ||
         grep -Fq '<!-- DAM private aliases -->' "$repair/wechat.conf"; then
        tmp=$(mktemp "$repair/.upgrade-XXXXXXXX")
        python3 -B -m dam.app_fonts maintenance/scripts/desktop-repair/wechat.conf | sed "s|@HOME@|$HOME|g" > "$tmp"
        if cmp -s "$tmp" "$repair/wechat.conf"; then unlink "$tmp"; else mv -fT "$tmp" "$repair/wechat.conf"; fi
      fi
    fi
    for f in maintain customize.py notify-build; do
      src="maintenance/scripts/desktop-repair/$f"
      if ! cmp -s "$src" "$repair/$f"; then
        tmp=$(mktemp "$repair/.upgrade-XXXXXXXX")
        install -m "$(stat -c %a "$repair/$f")" "$src" "$tmp"
        mv -fT "$tmp" "$repair/$f"
      fi
    done
  fi
fi
# Save the installed wrapper and its local capture backend for recovery.
for rel in .local/bin/cosmic-quickshot .local/lib/cosmic-quickshot/cosmic-quickshot; do
 if [[ -f "$HOME/$rel" && -x "$HOME/$rel" && ! -L "$HOME/$rel" && ! -e "$base/helpers/$rel" ]]; then
   install -Dm700 "$HOME/$rel" "$base/helpers/$rel"
 fi
done
for cmd in dam desktop-appearance-manager;do ln -sfn "$base/desktop-appearance-manager" "$bin/$cmd";done
install -m644 units/dam-scan.* units/dam-dwt.* units/dam-shortcuts.* units/dam-caps.* units/dam-keyboards.* "$units/"
if [[ ! -x "$base/dam-gui" || ! -e "$apps/local.cosmic.Appearance.desktop" ]]; then
    sed "s|@HOME@|$HOME|g" local.cosmic.Appearance.desktop >"$apps/local.cosmic.Appearance.desktop"
fi
desktop-file-validate "$apps/local.cosmic.Appearance.desktop"
install -m644 units/dam-performance.* units/dam-batch@.service units/dam-events@.service units/dam-packages.* units/dam-report.* "$units/"
for builder in cosmic-local-build@ desktop-repair@; do
  install -Dm644 units/cosmic-local-build@.service.d/dam-report.conf "$units/$builder.service.d/dam-report.conf"
done
install -Dm644 units/dam-policy@terminal.service.d/dam-report.conf "$units/dam-policy@terminal.service.d/dam-report.conf"
# Keep older locally installed theme variants intact. Only splice into known scripts.
python3 -B -m dam.icon_resources
# Leave an explicitly paused Bennu task paused on reinstall.
new_bennu=false
if [[ ! -e "$units/cosmic-local-build@bennu.service" ]]; then new_bennu=true; fi
install -m644 units/cosmic-local-build@bennu.{path,service} "$units/"
# Upgrade the existing Fcitx entry point only. Preserve custom launch commands
# and a previously paused build task.
tray_unit=cosmic-local-build@fcitx-tray
new_tray=false
wps_unit=cosmic-local-build@fcitx-wps
new_wps=false
tray="$HOME/.local/lib/cosmic-wowtype-settings"
launcher="$HOME/.local/lib/wps-fcitx5/fcitx5-wps"
if [[ -x "$launcher" && ! -L "$launcher" ]] &&
   { cmp -s "$launcher" ../wps-office/ime/fcitx5-wps ||
     [[ $(sha256sum "$launcher" | cut -d' ' -f1) =~ ^(7e7c294b412213990448f1b47f5ff7428119c735af8f2faf8859b75ce1d6cc86|00693bba4220824b2683fd0d7361c25bbd5216149513b01f5f9631485db071c8)$ ]]; }; then
 install -m755 ../wps-office/ime/fcitx5-wps "$launcher.new"
 mv "$launcher.new" "$launcher"
 if [[ -x "$tray/maintain" ]]; then
   if [[ ! -e "$units/$tray_unit.service" ]]; then new_tray=true; fi
   install -m644 maintenance/scripts/cosmic-wowtype-settings/{tray.patch,tray-icon.h} "$tray/"
   install -m755 maintenance/scripts/cosmic-wowtype-settings/build-tray "$tray/"
   install -m644 units/"$tray_unit".{path,service} "$units/"
   old="$base/dam/fcitx_tray.py"
   if [[ -f $old && ! -L $old && $(sha256sum "$old" | cut -d' ' -f1) == 66d5271e2c912f014d7eabe2be43f01a82d014423377acb1a13c30bff7260320 ]]; then
     rm "$old"
   fi
 fi
 if [[ ! -e "$units/$wps_unit.service" ]]; then new_wps=true; fi
 install -m644 ../wps-office/ime/classicui.patch "${launcher%/*}/"
 install -m755 ../wps-office/ime/build-classicui "${launcher%/*}/"
 install -m644 units/"$wps_unit".{path,service} "$units/"
fi
if [[ ! -e "$units/cosmic-local-build@.timer" ]]; then
 install -m644 maintenance/systemd/cosmic-local-build@.timer "$units/"
fi
# Only upgrade the four stock external watcher templates, never replace custom paths.
for f in maintenance/systemd/*.path; do
  dst="$units/${f##*/}"
  if [[ -f "$dst" && ! -L "$dst" ]] &&
      { sed 's|^PathChanged=%h/.local/state/desktop-appearance-manager/packages/.*|PathChanged=/var/lib/dpkg/status|' "$f" | cmp -s - "$dst" ||
        sed -E 's#packages/(icons|wowtype)$#packages/general#' "$f" | cmp -s - "$dst"; }; then
    install -m644 "$f" "$dst"
  fi
done
systemctl --user daemon-reload
"$bin/dam" seed-events
systemctl --user enable --now dam-packages.path dam-report.path
for key in shortcuts dwt; do
  if systemctl --user is-enabled --quiet "dam-$key.timer"; then
    systemctl --user disable --now "dam-$key.timer"
    systemctl --user enable --now "dam-$key.path"
  fi
done
systemctl --user try-restart 'cosmic-local-build@*.path' 'desktop-repair@*.path' \
    'dam-policy@*.path' 'dam-audit@*.path' dam-performance.path dam-scan.path
for unit in cosmic-colloid-icons cosmic-wowtype-settings; do
  if [[ -e "$units/$unit.path" ]]; then systemctl --user try-restart "$unit.path"; fi
done
"$bin/dam" maintain-performance
if "$new_bennu" && [[ -x /usr/bin/bennu ]]; then
 systemctl --user enable --now cosmic-local-build@bennu.{path,timer}
 systemctl --user start --no-block cosmic-local-build@bennu.service
fi
if "$new_wps"; then
 systemctl --user enable --now "$wps_unit".{path,timer}
 systemctl --user start --no-block "$wps_unit.service"
fi
if "$new_tray"; then
 systemctl --user enable --now "$tray_unit".{path,timer}
 systemctl --user start --no-block "$tray_unit.service"
fi
systemctl --user enable --now dam-performance.path dam-performance.timer
if "$new_memory"; then
 systemctl --user enable --now cosmic-input-memory.service
else
 systemctl --user try-restart cosmic-input-memory.service
fi
systemctl --user enable --now dam-window.service
# dam-scan.service runs discovery and icon adaptation together.
# COSMIC persists touchpad and shortcut settings. Leave automatic repair opt-in.
systemctl --user enable --now dam-scan.path dam-scan.timer
systemctl --user start dam-scan.service
if [[ -f "$HOME/.config/input-remapper-2/presets/AT Translated Set 2 keyboard/Caps-WowType.json" ]] || systemctl --user is-enabled --quiet dam-caps.timer; then
 systemctl --user enable --now dam-caps.path dam-caps.timer
 systemctl --user start dam-caps.service
fi
jobs=(dam-policy@{fonts,cursor,theme,flatpak,app-profiles,terminal,fcitx,session} dam-audit@{shell,boot,mirrors})
for job in "${jobs[@]}";do
 systemctl --user enable --now "$job.path" "$job.timer"
done
systemctl --user start "${jobs[@]/%/.service}"
systemctl --user enable --now dam-keyboards.path dam-keyboards.timer
systemctl --user start dam-keyboards.service
"$bin/dam" tasks
