# 从 COSMIC 迁移到 GNOME 50

**目标是保留日常操作习惯，让系统组件继续由发行版更新。** 先让 GNOME 和 COSMIC 共存，确认可以来回登录，再逐项恢复功能。全程使用发行版的 GNOME Shell、Mutter、libinput、Wayland、GDM、Nautilus 和 Fcitx 5。优先使用原生设置，其次选用户级 Shell 扩展。需要时修改自己的扩展，在扩展目录内构建和卸载。

不向桌面进程注入动态库，不修改厂商安装目录，不接管系统二进制，不把重编系统包作为迁移步骤。**五指手势和自定义隐私监测已取消**。不装对应服务，不改 GNOME 自带的安全提示、授权弹窗和录屏指示。三指拖动仍是期望，若原生设置与常规扩展无法完整覆盖，接受替代操作。

> 本文是一份迁移计划。已做软件包模拟、检查候选包文件、比对配置与代码。尚未在这台电脑安装或实测 GNOME。安装命令会改变系统，本文中的检查、安装和故障恢复分开执行。不要把全文当成一个脚本运行。

| 当前阶段 | 做到哪一步可以停 |
| --- | --- |
| [1. 准备与备份](#prepare) | 保存现有配置，可以离线找到本手册和回退步骤 |
| [2. 安装与首次登录](#install) | 两种桌面都能登录，GNOME 锁屏、唤醒、网络和终端正常 |
| [3. 同账户隔离](#isolation) | COSMIC 浮层、后台任务和重映射没有干扰 GNOME |
| [4. 中文输入与显示](#input) | 设置、终端、浏览器、WPS、搜索都能输入中文 |
| [5. 快捷键与手势](#keys) | 原生切换和搜索可用，组合键没有重复触发 |
| [6. 扩展落地顺序](#extensions) | 每次只增加一个扩展，出错能定位 |
| [7. 顶栏和 Dock](#panels) | 普通、最大化、全屏及多屏行为一致 |
| [8. 全部功能的去向](#features) | 知道哪些已有实现、哪些要开发、哪些接受差异 |
| [9. 验收和升级](#verify) | 有可重复执行的验收清单和可恢复的稳定版本 |
| [10. 排障与回退](#rollback) | 能单独关闭故障扩展或返回 COSMIC |

<a id="prepare"></a>

## 1. 准备与备份

### 1.1 适用范围

目标环境为在这台 **Pop!_OS 26.04 LTS** 电脑上使用 **GNOME 50 与 Wayland**。以下包名、显示管理器切换方式、模拟结果只适用于本机这套 APT 软件源。若改为全新安装 Fedora Workstation 或其他已带 GNOME 的系统，直接从第 3 节的检查开始，跳过本手册的 APT、COSMIC Greeter 和 GDM 切换命令。新系统没有的 COSMIC 文件、服务和旧补丁不用补装。

| 检查项 | 编写时的结果 |
| --- | --- |
| 当前桌面 | COSMIC，已安装 `pop-desktop`、`cosmic-session`、`cosmic-greeter`，只有 `cosmic.desktop` 会话 |
| 登录入口 | `/etc/X11/default-display-manager` 指向 `/usr/bin/cosmic-greeter`，由 `cosmic-greeter.service` 启动 greetd |
| 候选软件 | GNOME Shell 50.1、GNOME Session 50.1、GDM 50.3、Nautilus 50.2.2 |
| 输入 | Fcitx 5.1.19、WowType、GTK 3/4 和 Qt 5/6 前端，libinput 1.31.1 |
| 外观 | OPPO Sans、Maple Mono NF CN、Colloid、Bibata-Modern-Ice，内屏 200% 缩放 |
| 既有代码 | [COSMIC 功能快照](https://github.com/theonegis/cosmic-extensions/tree/01d7031805463f72ab62b12fe6a03802755f0b7f)、[原有 DAM](../cosmic/README.md)、[个人 GNOME 扩展仓库](https://github.com/theonegis/gnome-extensions) |

推荐先用一个普通测试账户体验 GNOME，再迁移主账户。新账户有独立的 dconf、自动启动和用户服务，能区分 GNOME 原生问题与个人配置冲突。系统级软件包、登录管理器和部分键盘映射仍与主账户共享。不要同时用同一账户运行两个图形会话。

### 1.2 只读检查

先确认能在本机用密码登录文本终端，有管理员权限，并保存所有文档。可按 `Ctrl+Alt+F3` 测试登录，完成后用 `exit` 退出，按实际图形会话所在的功能键返回。若无法进入文本终端，先准备其他可靠的恢复入口。

```bash
cat /etc/os-release
cat /etc/X11/default-display-manager
readlink -f /etc/systemd/system/display-manager.service
ls -l /usr/share/wayland-sessions/
df -h / /home
dpkg --audit
apt-mark showhold
apt-cache policy gnome-shell gnome-session gdm3 nautilus libinput10
```

若有未完成的包配置、磁盘空间不足或候选版本为空，先解决再继续。下面的多行示例使用 Bash。在原终端使用 Zsh 时，可先运行一次 `bash`。用户配置命令都用普通用户执行。

### 1.3 创建私有迁移记录

在原账户运行。文件保存在用户状态目录，不放进 Git。先单独备份文档和个人数据。下面仅保存桌面相关配置、扩展和检查记录。输入法目录可能含个人词库，勿对外公开。

```bash
(
  set -eu
  umask 077
  root="${XDG_STATE_HOME:-$HOME/.local/state}/gnome-migration"
  mkdir -p "$root"
  dest=$(mktemp -d "$root/before.XXXXXXXX")
  printf '本次备份目录 %s\n' "$dest"
  cat /etc/X11/default-display-manager > "$dest/display-manager.txt"
  readlink -f /etc/systemd/system/display-manager.service > "$dest/display-service.txt"
  apt-mark showmanual > "$dest/manual-packages.txt"
  dpkg-query -W -f='${binary:Package}\t${Version}\n' > "$dest/packages.tsv"
  systemctl --user list-unit-files --no-pager > "$dest/user-units.txt"
  systemctl --user list-timers --all --no-pager > "$dest/timers.txt"
  gsettings list-recursively org.gnome.desktop.wm.keybindings > "$dest/wm-keys.txt"
  if command -v dconf >/dev/null; then
    dconf dump /org/gnome/ > "$dest/gnome-before.ini"
  fi
  cd "$HOME"
  for rel in .config/cosmic .config/systemd/user .config/autostart .config/environment.d \
      .config/desktop-appearance-manager .config/input-remapper-2 .config/fcitx5 \
      .local/share/fcitx5 .config/ibus .config/gtk-3.0 .config/gtk-4.0 \
      .config/fontconfig .config/xdg-desktop-portal .config/mimeapps.list \
      .local/share/applications .local/share/gnome-shell/extensions \
      .config/cosmic-weather .config/cosmic-desktop-widgets .config/blur-app-shell \
      .config/cosmic-search-light .local/state/cosmic-search-light .xinputrc; do
    if [ -e "$rel" ] || [ -L "$rel" ]; then
      cp -a --parents -- "$rel" "$dest/"
    fi
  done
  printf '备份完成 %s\n' "$dest"
)
```

记下输出路径，确认最后显示「备份完成」。首次检查时本机没有 `dconf` 命令，因此下节安装 `dconf-cli` 后、首次进入 GNOME 前再做一次导出。已有 DAM 的用户可另外运行 `dam snapshot`，它只覆盖自己的管理范围。

<a id="install"></a>

## 2. 安装与首次登录

### 2.1 为什么选择 GDM

保留 COSMIC 的会话和软件包，把登录入口切换到发行版 GDM。GNOME Shell 50.1 的 [canLock()](https://github.com/GNOME/gnome-shell/blob/50.1/js/misc/loginManager.js#L34-L48) 查询 GDM，检查失败时返回 false，[主程序](https://github.com/GNOME/gnome-shell/blob/50.1/js/ui/main.js#L221-L222) 据此决定是否创建锁屏组件。能进入桌面不足以证明锁屏可用。切换登录管理器影响整台电脑的所有账户，安排在可以重启时操作。

[System76 多桌面说明](https://system76.com/support/desktop-environment/) 面向 Pop!_OS 24.04，可参考多会话选择方法。下列 26.04 清单按本机候选包单独核对过。

### 2.2 预览安装计划

本方案沿用已有 Fcitx 5 和 WowType，显式安装 GDM、钥匙环、控制中心、终端、文件预览、Portal 和扩展管理工具。用 `--no-install-recommends` 控制可选依赖，`--no-remove` 阻止移除现有软件包。初次不安装完整 Ubuntu 桌面、第二套输入法或第二个电源管理服务。日后发现缺少打印、蓝牙、文档查看等能力，再按需补装。

```bash
sudo apt-get update
gnome_packages=(
  gnome-session gnome-shell gnome-control-center
  gnome-shell-extension-prefs gnome-tweaks gnome-console
  nautilus gnome-sushi xdg-desktop-portal-gnome dconf-cli unzip
  gdm3 gnome-keyring libpam-gnome-keyring gnome-shell-extension-manager
)
LC_ALL=C apt-get -s --no-remove --no-install-recommends install "${gnome_packages[@]}"
```

编写时在本机现有软件包索引下模拟，结果为 **新增 109、移除 0、升级 0**。没执行实际更新与安装。索引更新后数量可能不同。逐项检查变更，尤其是 `pop-desktop`、`cosmic-session`、`cosmic-greeter`、`system76-power`、显卡驱动和 Fcitx。若出现移除、重要组件替换、依赖冲突或要求强行降级，停止并检查软件源。不要删掉 `--no-remove` 继续尝试。

### 2.3 确认后安装

仍在上一步的 Bash 中执行。若换了终端，重新定义包列表并先模拟。建议退出图形会话，在文本终端完成安装，防止显示管理器切换中断工作。使用终端逐项确认，出现默认显示管理器选择时选 **gdm3**。

```bash
sudo apt-get --no-remove --no-install-recommends install "${gnome_packages[@]}"
```

如果安装过程报错，先保存终端输出并检查 `dpkg --audit`，不要继续重启或强行切换登录服务。安装完成后检查磁盘上的下次登录入口。运行中的旧登录服务可能还在，属于正常情况。

```bash
cat /etc/X11/default-display-manager
readlink -f /etc/systemd/system/display-manager.service
grep -E '^(Name|Exec|DesktopNames)=' /usr/share/wayland-sessions/{cosmic,gnome}.desktop
gnome-shell --version
dpkg --audit
```

预期为 `/usr/sbin/gdm3` 和 `gdm.service`，包内 `gdm3.service` 指向 `gdm.service`。两份会话文件均应存在，GNOME 入口为 `/usr/bin/gnome-session --session=gnome`。若没有弹出选择框且默认入口仍是 COSMIC，可在确认 GDM 已安装后用 `sudo dpkg-reconfigure gdm3` 选 gdm3，再复查。两份入口不齐或配置不一致时先排查，不手工改 systemd 链接。

在主账户保存首次登录前的 GNOME 设置，单独记下输出路径。若在文本终端中用户总线不可用，回原桌面执行后再切换。

```bash
(
  set -eu
  umask 077
  root="${XDG_STATE_HOME:-$HOME/.local/state}/gnome-migration"
  mkdir -p "$root"
  dump=$(mktemp "$root/gnome-before.XXXXXXXX")
  dconf dump /org/gnome/ > "$dump"
  printf '%s\n' "$dump"
)
```

先阅读第 3 节。保存工作并正常重启，不在使用中的桌面重启显示管理器。GDM 选择用户后，在输入密码前打开齿轮选 **GNOME**。第一次不要选附带定制的其他会话。

### 2.4 零扩展基线

```bash
printf '%s / %s\n' "$XDG_CURRENT_DESKTOP" "$XDG_SESSION_TYPE"
gnome-shell --version
gnome-extensions list --enabled
systemctl --user --failed
systemctl --user show-environment | grep -E '^(XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE)='
```

应看到 GNOME 和 wayland。记录默认启用项，先不安装任何个人扩展。打开终端、设置、文件管理器，检查网络、声音、缩放和钥匙环。手动锁屏，确认必须验证身份才能返回，再试挂起和唤醒。锁屏失败时保持人在电脑旁，结束会话并回退排查。注销一次，在 GDM 中选择 COSMIC 复测登录、锁屏和解锁，再回到 GNOME。原登录页面的字体、动画、US 标签和加速方案只针对 COSMIC Greeter，不移植到 GDM。

<a id="isolation"></a>

## 3. 同账户隔离

### 3.1 先确认谁会跨桌面启动

以下清单来自现有用户单元。换账户后按实际结果处理。**先在原账户做检查，再决定是否修改。** 只想试用 GNOME 时，干净测试账户最省事。

```bash
systemctl --user list-dependencies --plain graphical-session.target
systemctl --user list-unit-files --state=enabled --no-pager |
  grep -E '^(cosmic-|dam-|desktop-repair@)' || true
systemctl --user list-timers --all --no-pager
systemctl --user show-environment | grep -E '^(XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE|GTK_IM_MODULE|QT_IM_MODULE|XMODIFIERS|LD_PRELOAD|FCITX_ADDON_DIRS)='
```

| 入口 | 本机情况 | 处理建议 |
| --- | --- | --- |
| `cosmic-app-grid`、`cosmic-search-light`、`cosmic-switcher` | 随通用图形会话启动，仅检查 Wayland | 限定到 COSMIC，避免双重响应和多余常驻 |
| `cosmic-input-memory`、`dam-window` | 依赖 COSMIC 窗口协议 | 限定到 COSMIC，GNOME 由 Shell 识别焦点窗口 |
| `cosmic-privacy` | 随图形会话启动 | 不在 GNOME 启动，也不移植其维护任务 |
| `cosmic-dynamic-power` | 不区分桌面 | 先限定到 COSMIC，测试 GNOME 电源设置后最多选一套自动策略 |
| `cosmic-desktop-widgets` | 已随 `cosmic-session.target` 启动 | 保持现状，不挂到 GNOME |
| `cosmic-local-build@*.path/timer`、`desktop-repair@*.path/timer` | 独立监听软件包和定时检查 | 共存期区分旧桌面维护与新会话。转为 GNOME 日用后按任务暂停 |
| `dam-policy@`、`dam-keyboards`、`dam-scan`、`dam-caps` 等 | 可能改写共享配置或键盘预设 | 查看日志，重点检查启动器、输入法环境和映射。不要把整套 DAM 安装到新账户 |

### 3.2 主账户双桌面共存时的可选隔离

若两个桌面中 `systemctl --user show-environment` 能分别看到准确的 `XDG_CURRENT_DESKTOP=COSMIC` 和 `XDG_CURRENT_DESKTOP=GNOME`，可用下面的方式给七个**个人服务**添加启动条件。先在两个会话核实值。如为空、包含多段桌面名或在切换后残留旧值，先解决环境导入问题，暂用测试账户。以下条件要求完全匹配。

先检查每个单元的来源和现有条件，按实际安装情况选择。不要限制 `graphical-session.target` 本身。下面只创建之前不存在的专用文件，不重启已运行的进程。在原账户操作，完成后正常注销并登录目标桌面。

```bash
(
  set -eu
  base="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  for name in cosmic-app-grid cosmic-search-light cosmic-switcher cosmic-input-memory \
      cosmic-privacy cosmic-dynamic-power dam-window; do
    [ -f "$base/$name.service" ] || continue
    dir="$base/$name.service.d"
    file="$dir/95-gnome-migration-cosmic-only.conf"
    if [ -e "$file" ] || [ -L "$file" ]; then
      printf '已存在，跳过 %s\n' "$file"
      continue
    fi
    mkdir -p "$dir"
    (set -C; printf '%s\n' '[Unit]' 'ConditionEnvironment=XDG_CURRENT_DESKTOP=COSMIC' > "$file")
    printf '已创建 %s\n' "$file"
  done
  systemctl --user daemon-reload
)
```

保存「已创建」清单。条件只在服务启动时检查，已经运行的进程不会自动退出。切到 GNOME 后运行以下只读命令，预期没有这些用户服务在运行。若仍在运行，检查 `systemctl --user cat 单元名`、管理器环境、是否同时有其他会话，不要直接杀桌面进程。

```bash
systemctl --user list-units --state=running --type=service --no-pager |
  grep -E 'cosmic-(app-grid|search-light|switcher|input-memory|privacy|dynamic-power)|dam-window' || true
```

撤销时仅将刚刚**实际创建**的文件逐个改名为以 `.conf.off` 结尾的文件，再执行 `systemctl --user daemon-reload` 并重新登录。保留原本已有的同名文件、其他 drop-in 和启用状态。

### 3.3 停止旧补丁的后台构建

会话条件不能阻止 `.path` 和 `.timer` 单独触发的后台构建。共存期间保留仍需用于 COSMIC 回退的任务。若要彻底停止旧补丁的自动维护，先用 `dam tasks` 和 `systemctl --user list-unit-files` 记录启用状态，确认当前没有编译任务正在发布，再逐个暂停。示例只针对已经确认不再需要的任务。

```bash
dam tasks
dam patches
```

**停用操作也影响同一用户的 COSMIC**，需要保留其原有自动维护时跳过。决定停用时，分别运行 `dam disable privacy` 和 `dam disable drag`。暂停不会卸载构建产物或卸载已载入的库。按同样方法评估 `comp`、`panel`、`workspaces`、`files`、`tabler`、`terminal`、`notifications`、`warp`、`fcitx-tray`、`fcitx-wps`、`bennu`。不主动运行 `dam run` 重建旧补丁。以后只对原来启用且本次暂停的任务使用 `dam enable 任务名`。系统级的登录维护、固件探测、输入设备服务单独评估，不批量停用。

### 3.4 启动器、库和键盘映射

同一账户的用户级 desktop 文件会覆盖系统同名文件。仅禁用 Shell 扩展或 DAM 仍可能走旧入口。先看命令和文件来源，不公开日志中的私人路径。

```bash
type -a warp-terminal fcitx5
grep -lE 'desktop-repair|wps-fcitx5|LD_PRELOAD|cosmic-(app-grid|search-light|switcher)' \
  "$HOME"/.local/share/applications/*.desktop "$HOME"/.config/autostart/*.desktop 2>/dev/null || true
grep -H -E '^(OnlyShowIn|NotShowIn|Exec)=' "$HOME/.config/autostart/org.fcitx.Fcitx5.desktop"
```

- Warp 的 `~/.local/bin/warp-terminal` 可能加载私有 `libwayland-client`。GNOME 先从 `/usr/bin/warp-terminal` 验证原版，再用圆角扩展。不要把旧库加入 GNOME 环境。
- COSMIC 的 `~/.local/bin/cosmic-comp` 曾为手势加载额外库。GNOME 启动入口保持发行版原样，不给 `gnome-shell`、GDM 或全局环境设置 `LD_PRELOAD`。
- 检查 `~/.config/input-remapper-2` 的当前预设和自动加载。原方案把 Alt+Tab、Super+Tab 及松键变成 F17、F18、F16，可能令 GNOME 收不到原组合键。先保存旧预设，在 Input Remapper 中停用对应映射并确认已停止注入。检查 `dam-keyboards`、`dam-caps` 是否又切回旧预设。需要时只保留 Caps 短按/长按，内置及 USB、蓝牙键盘分别测一遍。
- 本机曾为 input-remapper 配置首次登录触发。预设可能跨图形会话残留，详见[登录加载说明](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam/backend/system/input-remapper-login/README.md)。换用户并不一定能清除正在执行的硬件映射。
- 不把 `~/.config/cosmic`、历史桌面环境变量或整个 `~/.local/bin` 复制到新账户。对出现冲突的启动项逐个备份和恢复，保留原有 MIME 关联。

<a id="input"></a>

## 4. 中文输入、字体和缩放

### 4.1 主路线沿用 WowType

本机已有 Fcitx 5、WowType 和各工具包前端。GNOME 里的候选面板用 [Input Method Panel（Kimpanel）](https://extensions.gnome.org/extension/261/kimpanel/) 对接。已有 WowType 包还提供了 `wowtype-theme@gloridust.github.io`，本机的元数据包含 GNOME 50。按 [WowType 说明](https://github.com/Gloridust/WowType) 和 [Fcitx Wayland 指南](https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland#GNOME) 检查。只选一个输入框架负责当前会话。

```bash
im-config -m
pgrep -a -x fcitx5 || true
pgrep -a -x ibus-daemon || true
fcitx5-remote -n
gnome-extensions list | grep -Ei 'kimpanel|wowtype' || true
```

1. 在 GNOME 登录后先检查能否输入。没有 Fcitx 进程时，先看系统输入法配置。本机原有自启动文件写了 `OnlyShowIn=COSMIC;`，且指向会加载定制模块的 `fcitx5-wps` 包装器。不要直接去掉这行。
2. 已有 Fcitx 配置但没有启动进程时，先用 `/usr/bin/fcitx5 -d` 临时测试一次。确认输入正常且确实缺少自启动入口后，才创建一个**独立文件** `~/.config/autostart/local-gnome-fcitx5.desktop`，内容如下。若由 im-config 或系统会话启动了 Fcitx，跳过这个文件，防止重复。
3. 按第 6 节方法单独装 Kimpanel，验证中文候选窗后再启用 WowType 主题。首次安装后注销重登。调整字号优先使用 WowType 设置。中、A、US 三个线框指示图标可在 Shell 中按输入状态绘制，放弃重编 Fcitx 托盘模块。
4. 用 `wowtype-check` 和 `fcitx5-remote -n` 核对状态。分别在 GTK、Qt、浏览器、概览搜索和 WPS 中测拼音、翻页、鼠标选词、Esc 取消、切换窗口和外接屏。桌面搜索与普通应用的候选窗可能由不同组件绘制。
5. 本机 `~/.config/environment.d/85-wowtype.conf` 设置了 `XMODIFIERS` 和 `QT_IM_MODULE`，跨桌面生效。对照原配置逐项测试。不要为修一个应用把所有应用强制切成 X11，或全局覆盖 GTK 输入模块。

```ini
[Desktop Entry]
Type=Application
Name=Fcitx 5 for GNOME
Exec=/usr/bin/fcitx5 -d
OnlyShowIn=GNOME;
NoDisplay=true
```

若决定改用 IBus + Rime，在独立测试账户先模拟 `apt-get -s --no-remove install ibus ibus-rime`，在 GNOME 设置中添加 Rime 输入源。不要同时启动上述 Fcitx 入口。核对 WPS 与 Qt 的输入法变量，切换前备份词库。两套框架的配置位置、词库同步和候选窗主题分别处理。

### 4.2 显示和应用外观

- 在设置中先选内屏原生分辨率、200% 和实际支持的刷新率，测试外屏不同缩放和拔插。不要照搬 COSMIC 的缩放环境变量或整段覆盖 Mutter 的 `experimental-features`。
- 用 `fc-match 'OPPO Sans'`、`fc-match 'Maple Mono NF CN'` 核对返回的实际字体。Tweaks 中分别选界面、文档和等宽字体。图标可沿用现有 Colloid 变体，或安装 [Colloid Tabler](../colloid-tabler-icons/README.md)，按需修正旧启动项。光标先试 Bibata-Modern-Ice、逻辑尺寸 24。不要统一强制所有 XWayland 程序使用双倍光标。
- 保留 [WPS 的原适配说明](../wps-office/README.md) 供对照。先原版测试，再按应用设置缩放、输入法和字体。WPS 内部的 Qt 选项页、自绘光标和自绘文字不受 Shell 主题完整控制。纯扩展方案接受原生差异，不安装额外注入库或重编候选窗模块。
- 微信分别检查数字、Emoji、输入、发文件弹窗。Kvantum Manager 在 GNOME 先用原程序测试，原有 [COSMIC 专用启动器](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-kvantum/) 只为规避特定协议问题。

<a id="keys"></a>

## 5. 快捷键和触控板

### 5.1 先读取，再改动

先保留一条能用鼠标打开总览和终端的路径。在 GNOME 设置的「键盘 → 查看及自定义快捷键」中逐项配置。扩展自己的快捷键在扩展偏好中设置。[GNOME 键盘快捷键说明](https://help.gnome.org/gnome-help/keyboard-shortcuts-set.html)。本机候选包的默认值只用于定位冲突，以实际读数为准。

```bash
gsettings get org.gnome.mutter overlay-key
gsettings get org.gnome.mutter dynamic-workspaces
gsettings get org.gnome.mutter workspaces-only-on-primary
gsettings list-recursively org.gnome.desktop.wm.keybindings
gsettings list-recursively org.gnome.shell.keybindings
gsettings list-recursively org.gnome.settings-daemon.plugins.media-keys
gsettings list-recursively org.gnome.desktop.peripherals.touchpad
```

| 目标操作 | 常见冲突和落地方法 |
| --- | --- |
| 单按 Super、Super+/ 不弹面板 | 等 Super+A 和鼠标入口可用，再清空 Mutter 的 overlay-key。检查 Super+/ 是否被扩展占用，不禁用 Super 修饰键 |
| Super+Space 打开应用网格 | 先保证 Ctrl+Space 可切输入法。输入源切换常占用 Super+Space 及反向组合，仅移除冲突项。第一阶段用原生应用视图，后续交给自定义网格 |
| Alt+Space 打开 Search Light | 把窗口菜单移到其他未占用组合或保留标题栏右键，再绑定搜索扩展 |
| Super+A 打开 Overview | GNOME 默认是应用视图。先改应用视图，再分配给 `toggle-overview` |
| Alt+Tab 逐窗口，Super+Tab 逐应用 | 默认两者都可能分给应用切换。将 Alt+Tab 移给窗口切换，同时设置两组 Shift 反向键。先确认旧 F16–F18 转发已停用 |
| Super+D 显示桌面 | 绑定「隐藏所有普通窗口」，再次触发应能返回。五指外张不参与 |
| Super+Q/H/M 关闭、最小化、切换最大化 | 先查 Super+M 的消息列表绑定，保留 Super+V 作为通知入口。原 Alt+F4 可同时保留 |
| Super+E/I/B/Enter/T | 分别打开文件、设置、浏览器、原版 Warp、终端。先确认命令存在。Super+B 可能用于通知焦点 |
| Super+S 交互截图 | 先移开快速设置的 Super+S，保留 Print 作为退路 |
| Super+Ctrl+S、Super+Alt+S | 分别测试全屏截图与当前窗口截图。GNOME 全屏可能含全部显示器，需要单屏时用区域选择。检查辅助功能冲突 |

需要用命令调整时，以下只示范如何单独停用左 Super 的原生总览入口。先记录 `get` 的结果，再在 GNOME 中执行。若之前是自定义值，恢复原值，不直接重置全局键位。

```bash
gsettings get org.gnome.mutter overlay-key
gsettings set org.gnome.mutter overlay-key "''"
```

### 5.2 触控板分两轮

1. **第一轮用原生手势。** 先测试双指滚动、点击、轻触拖动、打字防误触、工作区和总览。GNOME 50.1 的 [SwipeTracker](https://github.com/GNOME/gnome-shell/blob/50.1/js/ui/swipeTracker.js) 有自己的手指数和事件处理。保留系统导航，先确认没有额外层改写事件。
2. **第二轮只装一个手势扩展。** 可评估 [Touchpad Gesture Customization](https://extensions.gnome.org/extension/7850/touchpad-gesture-customization/)。优先让四指左右跟随原生工作区，上滑进入总览，下滑在普通桌面最小化焦点窗口。在总览内下滑优先退出总览。配置没有对应动作时可在自有 Shell 扩展中处理已上报的事件。
3. **三指拖动按能力验收。** 分别试拖窗口、跨文件夹拖文件、快速选字和松手。只能移动窗口时，其他操作保留轻触拖动或按住触控板拖动。已有 [gnome-three-finger-drag](https://github.com/theonegis/gnome-extensions/tree/main/gnome-three-finger-drag) 使用 libinput 兼容层，超出本方案，不运行其安装脚本。也不启用 COSMIC 的 `drag.so`、`drag.patch`、`contacts.patch`、`five.patch`。
4. 最后加入 Cube 测试正向、反向和中途取消。若动作触发两次或动画脱离手指，先关额外手势扩展，验证原生手势和 Cube。宁可保留默认指法，也不通过改输入栈解决。

<a id="extensions"></a>

## 6. 扩展落地顺序

### 6.1 安装纪律

先用 Extension Manager 查看扩展描述、来源、支持的 Shell 主版本和权限影响。个人仓库已有修改时，优先评估那份代码，避免同一功能同时运行商店版、个人版和发行版。GNOME 扩展可以访问 Shell 内部代码，使用受信来源且能回退的版本。参见 [GNOME 扩展架构](https://gjs.guide/extensions/overview/architecture.html)。

- 查看版本用 `gnome-shell --version`。声明支持 50 只是入选条件。若只支持到 49，跳过，不修改版本声明绕过检查。
- 优先用户目录 `~/.local/share/gnome-shell/extensions/`。发行版已有的扩展可能在 `/usr/share/gnome-shell/extensions/`。用 `gnome-extensions info` 确认实际路径，不覆盖系统副本。
- 个人仓库各子目录分别维护，按子项目 README 的安装说明生成扩展包。允许构建自己的扩展、编译资源和设置 schema。不要以管理员身份运行项目构建脚本，不整仓执行安装，也不把 COSMIC 的 systemd 服务搬进来。
- 每加一个扩展先验收，再进入下一项。首次安装后 Shell 未识别时先注销重登。Wayland 不使用 Alt+F2 后输入 r 的重启办法。

常用命令如下，`UUID` 从列表复制，`PACK.zip` 指实际扩展包。按需单条使用，停用命令供排障。

```text
gnome-extensions list
gnome-extensions list --enabled
gnome-extensions install ./PACK.zip
gnome-extensions info UUID
gnome-extensions enable UUID
gnome-extensions prefs UUID
gnome-extensions disable UUID
```

### 6.2 分批启用

| 顺序 | 组件及候选来源 | 完成条件 |
| --- | --- | --- |
| 1 | Kimpanel、已安装的 WowType 主题 | 先能在 GNOME 搜索和应用内输入，再调整外观 |
| 2 | [Dash to Dock](https://extensions.gnome.org/extension/307/dash-to-dock/) | 底部固定、图标居中、保留工作区，验证最大化和全屏 |
| 3 | [个人 Search Light](https://github.com/theonegis/gnome-extensions/tree/main/search-light) | Alt+Space、中文搜索、Esc、计算器，保留原生总览入口 |
| 4 | [个人圆角](https://github.com/theonegis/gnome-extensions/tree/main/rounded-window-corners) 或 [Rounded Window Corners Reborn](https://extensions.gnome.org/extension/7048/rounded-window-corners-reborn/) | 仅启用一个。普通窗口有圆角，最大化直角，弹窗无重复描边 |
| 5 | [个人 Blur my Shell](https://github.com/theonegis/gnome-extensions/tree/main/blur-my-shell) | 先开顶栏再开 Dock、菜单、少量窗口。单一对象只保留一层模糊 |
| 6 | [个人 Desktop Cube](https://github.com/theonegis/gnome-extensions/tree/main/gnome-desktop-cube) 或 [上游 Desktop Cube](https://extensions.gnome.org/extension/4648/desktop-cube/) | 只开一份。个人版声明支持 46–51，仓库记载实测为 46，50 需复测 |
| 7 | [个人托盘管理器](https://github.com/theonegis/gnome-extensions/tree/main/gnome-hide-tray-icons) | 与另一套 AppIndicator 实现二选一，验证 FlClash、微信和输入法图标 |
| 8 | [Desktop Icons NG](https://extensions.gnome.org/extension/2087/desktop-icons-ng-ding/) 与桌面小组件 | 先验证图标与拖动，再接小组件。切换工作区时不遮窗口、不吞点击 |
| 9 | 自研面板联动、网格、天气、双切换器与窗口规则 | 按下两节分项开发，每项有独立开关和卸载路径 |

不要默认同时安装多套 Dock、任务栏、全局主题和顶栏替换扩展。已有 [Zorin Taskbar 用户版](https://github.com/theonegis/gnome-extensions/tree/main/gnome-zorin-taskbar) 可留作另一种布局，当前目标为上方状态栏加下方 Dock。

<a id="panels"></a>

## 7. 顶栏与 Dock 联动设计

本机当前顶栏在所有输出，底部 Dock 在内屏。两者边距为 4，均预留工作区域，禁用自动隐藏，最大化时切换样式。GNOME 默认顶栏和多屏策略与 COSMIC 不同，先完成主屏，副屏顶栏另行验证。使用显示器身份和主屏回退策略，不把旧输出名写死。

| 情况 | 顶栏 | Dock |
| --- | --- | --- |
| 普通窗口、空桌面 | 横向铺开，顶部和两侧留约 4 个逻辑像素，圆角磨砂 | 只包住图标，底部留空，居中悬浮 |
| 存在可见的完全最大化主窗口 | 贴紧上边和左右两侧，外角收直，减弱阴影 | 背景向两侧延展至屏幕边缘，贴底，图标保持居中、原尺寸和间距 |
| 弹出模态窗口、菜单、通知 | 维持主窗口状态 | 不收缩、不跳动 |
| 最后一个最大化主窗口被最小化、关闭或移出 | 恢复悬浮 | 恢复紧凑 |
| 左右分屏或仅纵向最大化 | 初版按普通窗口处理 | 以后可单独增加分屏策略 |
| 真全屏视频、演示 | 让系统隐藏 | 同屏隐藏，退出后重算 |
| 切工作区、进入总览、热插拔 | 避免动画中重复切形，结束后重算 | 不叠加第二份 Dash，不改变其他屏幕 |

**实现建议**

1. 用同一个 Shell 扩展计算每个输出的状态。只统计该输出、当前工作区可见的普通主窗口，排除最小化、菜单、对话框、桌面和扩展自己的图层。横向和纵向最大化须同时成立。不要只看焦点窗口，避免切到小弹窗就改变样式。
2. 观察窗口创建、销毁、最小化、最大化、跨屏移动、工作区切换及显示器变化。把一帧内的多次通知合并，取消过期动画。锁屏时释放交互，不修改解锁界面。
3. 保留稳定的上下预留高度，只改变内部背景的边距、圆角、透明度和宽度。建议约 180 毫秒的短过渡。关闭系统动画时直接切换。不要在每帧写 GSettings 或反复让最大化窗口重新分配尺寸。
4. [Open Bar](https://extensions.gnome.org/extension/6580/open-bar/) 的 Floating 和 Window-Max 可参考，检查时商店列出的支持版本止于 49，不作为 GNOME 50 的安装依赖。[Dash to Dock 配置](https://github.com/micheleg/dash-to-dock/blob/master/schemas/org.gnome.shell.extensions.dash-to-dock.gschema.xml#L311-L318) 已有展开和图标居中选项，按窗口自动联动仍需扩展逻辑。优先变更背景层，不能稳定接入时暂留固定悬浮 Dock。
5. 停用扩展时断开信号，移除额外背景和样式，恢复原设置。原生顶栏和 Dock 应立即可用。多屏方案若复制状态图标，需另测弹窗锚点、键盘导航和缩放。

<a id="features"></a>

## 8. 功能逐项迁移表

表中「已有基础」表示能找到原生功能、扩展或可复用代码，不代表已在 GNOME 50 验收。「需开发」表示需要改自己的扩展或数据工具。上游行为不同且没有扩展接口时，按最后一列取舍。

### 8.1 工作区、窗口与磨砂

| COSMIC 使用习惯 | GNOME 路线 | 验收或取舍 |
| --- | --- | --- |
| 顶部横向工作区、拖到末尾新增 | 原生动态工作区，另调总览缩略图布局 | 保留最后一个空白工作区，不添加加号。多屏独立工作区与 GNOME 主屏/同步模式有差异 |
| 固定空工作区、顶栏圆点 | 需开发小型 Shell 扩展 | 左侧两个入口后显示圆点和激活长条，点击切换。固定空工作区若影响动态回收，先不做 |
| 12 px 预览圆角及齿轮图标修复 | 总览窗口克隆、图标映射 | 测 ChatGPT 等大窗口、微信、云盘、最小化窗口。内容始终清楚，禁止对窗口内容本身加模糊 |
| 3D Cube | 复用 Desktop Cube | 检查动画取消、快速往返、多屏和电池表现。掉帧时优先停用 Cube |
| 每应用磨砂 | Blur my Shell 已有基础，需补规则 UI | 对照原应用 ID、别名、白名单、强度和不透明度。终端先用应用自带透明背景。强制降低窗口不透明度会影响文字 |
| Search Light、切换器磨砂 | 为扩展自己的背景层单独配置 | 文字、图标和预览保持清晰。只设置一层底板。不要照搬 COSMIC 的强度数字 |
| 窗口圆角、阴影和焦点框 | 圆角扩展加窗口分类 | 普通主窗保留，最大化、全屏、模态、已自绘阴影的窗口单独豁免。微信发送、WPS 选项、输出 PDF、闪屏和 Warp 四角逐项验收 |
| 位置、尺寸和最大化记忆 | 需开发，使用 [Meta.Window](https://mutter.gnome.org/meta/class.Window.html) | 按应用记录普通主窗口，恢复时限制在可用区域，跳过附属窗口、固定尺寸和全屏。测试拔屏和多窗口最后关闭顺序 |
| 最大化转分屏 | 先测原生平铺 | 必要时只做一次窗口尺寸请求，用户已拖动即放弃。不复刻 Wayland 协议内部重试补丁 |

### 8.2 应用入口、搜索和切换

GNOME Wayland [不支持原 GTK 4 Layer Shell 路线](https://github.com/wmww/gtk4-layer-shell#supported-desktops)。复用旧项目的算法、配置迁移和测试思路，浮层由 Shell 的 GJS、St 与 Clutter 绘制。独立设置窗口和重计算任务继续优先用 Rust。不要让网络、文件检索或进程扫描阻塞 Shell 主线程。

| 组件 | 需要保留的细节 | 第一阶段替代 |
| --- | --- | --- |
| Launcher | 无分组、宽屏十列、最大高度 80%、少量结果自动收高、顶部搜索位置不变。长名称悬停原位展开，点击空白或 Esc 退出，删除键编辑文字 | 原生应用视图，较窄屏幕允许减少列数 |
| 应用右键 | 隐藏立即刷新，固定加入 GNOME 收藏并显示勾选。提供取消固定和管理隐藏项 | 默认只在自有网格隐藏。用户级 `Hidden=true` 可能使启动项在其他桌面也消失，需另设明确的全局选项 |
| Search Light | 中文、拼音、文件、设置、计算、命令。默认 7 项，0–50 可调，成功搜索启动计分，7 天半衰期，不记录搜索词。与网格统一细滚动条 | 个人 Search Light 加原生搜索提供程序。先确认个人版本实际支持项，再补动态排序 |
| 常驻与性能 | 缓存应用索引，关闭浮层取消检索。滑块建议平时 3 px、悬停 5 px、命中区 13 px | GNOME 自带网格和搜索是 Shell 的组成部分。不要模仿 COSMIC 禁用两个原版服务的安装脚本 |
| 双切换器 | Alt+Tab 跨屏跨工作区，固定 16∶9 底板，内容等比居中，至少留 8 逻辑像素。Super+Tab 按应用分组。快按也有反馈，反向、松键和 Esc 都正确 | 先用系统分开的窗口和应用快捷键。需精确外观和短按显示时再实现扩展 |
| 应用图标 | 复用 [Unite App Icons](https://github.com/theonegis/cosmic-extensions/tree/main/unite-app-icons) 生成思路、Colloid 图标名、desktop ID 和 StartupWMClass 规则 | 分别核对 Dock、搜索、切换器、总览、启动应用和系统监视器。Shell 改图标不能保证独立应用同步修复 |

### 8.3 桌面、顶栏与文件

| 项目 | 做法与通过标准 |
| --- | --- |
| 天气 | 顶栏与桌面共用一个异步数据源。保留多城市收藏、中文与拼音、当地月日和星期、未来 5 小时及 5 天。大陆城市沿用 UApi 与 Open-Meteo 回退，密钥留在本地。刷新时按钮旋转，失败变色或换图标，保留已有预报 |
| 月历 | 周一开始，左右翻月，今天高亮，可一键返回。月份切换不移动卡片 |
| CPU / RAM | 复用原采样逻辑，CPU 青绿、内存青蓝。支持花瓣、四叶草、圆盘、方糖轮廓。先完成圆角底板，复杂遮罩分步做。移除组件后停止采样 |
| 设备状态和网络 | 电池区分插电和充电，按实际端口区分扬声器、有线和蓝牙耳机、内置与外接麦克风。保留上下行及 24 秒趋势，避免隧道重复统计。只读默认设备状态，无需打开麦克风 |
| 卡片交互 | 参考 [Desktop Widgets](https://extensions.gnome.org/extension/5156/desktop-clock/) 的交互。卡片在壁纸上、窗口下，按屏保存相对位置。天气和月历四档尺寸，拖动时约 12 px 对齐、16 px 间距。DING 可能截获指针，先独立验收再协调桌面菜单 |
| 顶栏和通知 | 用象征图标或 SVG 保留 Tabler 线框风格，Wi-Fi 强度、电量、充电、静音和通知状态可辨。通知历史、弹窗字体用 Shell 样式实现。原生快速设置没有逐项对应的 COSMIC 小程序 |
| 运行应用管理 | 基于[个人运行应用扩展](https://github.com/theonegis/gnome-extensions/tree/main/gnome-topbar-running-apps)另做左侧入口和列表。保留按窗口分组、最小化窗口、进程身份复核、二次确认和退出后再重启。PID 或同名程序不足以证明归属。无法确认时禁用强制操作，先用系统监视器 |
| 文件打开 | 在文件属性或「打开方式」设置默认应用。分别从 Nautilus 与桌面双击 Word、Excel、PDF、图片、压缩包。不得误交给聊天程序。独立文件管理器的行为要分别验收 |
| 空格预览和桌面重命名 | 使用 [Nautilus 文件预览](https://help.gnome.org/gnome-help/files-preview.html) 和 Sushi。桌面 F2 重命名、Enter 打开。桌面空格改名、右键新增组件、右上角向下排列及文字阴影优先改 DING 用户扩展 |
| 特殊文件操作 | [Nautilus 公开扩展点](https://gnome.pages.gitlab.gnome.org/nautilus/) 不能任意替换所有内部按键或默认动作。Peek、Ctrl+空格详情、压缩包双击规则不完全一致时用菜单或原生替代，不重编文件管理器 |
| 原组件退役 | 不迁移 COSMIC Panel 嵌套输入转发、弹窗首帧补丁、COSMIC Terminal 菜单补丁和 Bennu 补丁。改用 GNOME 对应应用时，复测输入法打开菜单、隐藏文件与 `.hidden` 规则 |

### 8.4 DAM、系统服务与维护成本

GNOME 不需要复制旧的合成器、面板、文件管理器和工作区组件自动编译流程。新维护清单只保留版本记录、扩展启用状态、偏好备份、冲突检查和手动验收。原 DAM 仍负责保留的 COSMIC 桌面，勿直接用其安装器适配 GNOME。

- **迁移数据时**，可复用城市、布局、常用应用分数、图标别名、字体与主题资源。只按格式导入需要的数据，路径、城市历史和应用使用记录不入库。
- **保留独立配置时**，电源自动切换、插拔提示音、休眠、热插拔与 Goodix 固件探测沿用系统工具，逐项验证。保留低电量警报。不为迁移变更驱动、引导器、固件或软件源。
- **比较性能时**，以相同显示器、缩放、供电、应用和壁纸比较无扩展、只开 Dock、再开磨砂、最后开 Cube 的效果。记录登录到可操作时间、窗口拖动、连续切换、空闲占用和耗电。异常时按加入顺序逆序停用，先验证再考虑优化。
- **本次不迁移**五指动作、自定义隐私历史及授权管理、强制修改 GDM 的短标签和旧登录解码优化。系统原有授权与锁屏机制保持启用。

<a id="verify"></a>

## 9. 验收与系统升级

### 9.1 每批验证

- [ ] GNOME 与 COSMIC 均可登录、注销、手动锁屏、挂起、唤醒和解锁。
- [ ] GNOME 会话使用 Wayland，未运行 COSMIC 浮层和隐私服务，未加载旧的输入栈或 Warp 库。
- [ ] 内外屏字体和光标合适，插拔外屏后窗口可找回。平铺、最大化和全屏没有多余边框。
- [ ] Ctrl+Space、Caps 和中英文候选词工作正常。测试 GTK、Qt、浏览器、微信、WPS、Shell 搜索。
- [ ] 连续快按、长按和反向切换各 10 次，窗口和应用模式不串键。内外键盘分别复测。
- [ ] 四指、总览和 Cube 没有重复触发。三指不能完整拖动时记录替代手段。
- [ ] 顶栏与 Dock 在两块屏幕、不同工作区、模态弹窗和真全屏下符合第 7 节。图标位置不抖动。
- [ ] 搜索栏固定，网格隐藏/收藏即时变化。天气断网保留缓存，耳机和麦克风变化正确，桌面图标与卡片可以分别点击。
- [ ] 从桌面和文件管理器分别打开常用文档，空格预览、默认应用、文件选择器和屏幕共享正常。
- [ ] 关闭新增扩展后原版桌面功能恢复。已完成一次 COSMIC 回退演练。

### 9.2 留存稳定版本

在稳定的 GNOME 会话中执行。升级前后各做一次，保存到不同目录。dconf 导出可能包含扩展偏好和个人信息，只留在本机。

```bash
(
  set -eu
  umask 077
  root="${XDG_STATE_HOME:-$HOME/.local/state}/gnome-migration"
  mkdir -p "$root"
  stable=$(mktemp -d "$root/stable.XXXXXXXX")
  gnome-shell --version > "$stable/version.txt"
  gnome-extensions list --enabled > "$stable/enabled.txt"
  gnome-extensions list > "$stable/all.txt"
  while IFS= read -r uuid; do
    gnome-extensions info "$uuid"
  done < "$stable/enabled.txt" > "$stable/details.txt"
  dconf dump /org/gnome/ > "$stable/gnome.ini"
  printf '已记录 %s\n' "$stable"
)
```

另外记录个人扩展仓库的 Git 提交和可用安装包。启用列表不能恢复扩展代码，dconf 也不包括所有扩展自有文件。GNOME 大版本升级前检查各扩展的兼容声明，预留一次原生会话登录。升级后按第 6 节顺序恢复，不通过强制忽略版本检查来启用旧扩展。

<a id="rollback"></a>

## 10. 排障与回退

### 10.1 常见故障

| 现象 | 先检查 | 恢复方式 |
| --- | --- | --- |
| 登录界面没有 GNOME | 是否已选用户、GNOME 会话文件、GDM 默认入口 | 核对第 2 节。若未准备好就选 COSMIC，勿删除原会话 |
| 进桌面黑屏或循环登录 | 进入文本终端，查 GDM 日志与扩展目录 | 按 10.2 暂停用户扩展，仍失败则按 10.3 返回 COSMIC |
| 无法锁屏或休眠后直接回桌面 | 是否真的由 GDM 登录、是否有两套锁屏程序 | 停止使用该会话，回已验证的环境。不要关闭认证或放宽锁屏策略 |
| 顶栏消失、Dock 重复、圆角出现黑边 | 同时运行的 Dock、主题和窗口特效扩展 | 先停最后加入的一项，再分开测圆角、模糊和动画 |
| 组合键无反应或触发两次 | Input Remapper、GNOME 原生键位、同名扩展 | 临时停旧映射，先验证原生快捷键 |
| 搜索无法输入中文 | Fcitx 进程、Kimpanel、输入源、Shell 内普通搜索 | 先验证应用输入，再逐个启用面板和 WowType 主题 |
| Flatpak 文件选择或屏幕共享异常 | 会话环境、Portal 后端、个人 overrides | 保留两套桌面后端，检查 [Portal 选择规则](https://flatpak.github.io/xdg-desktop-portal/docs/portals.conf.html)。本机候选 GNOME 文件优先 gnome 再 gtk，不要把全局默认强制成 cosmic |
| WPS 或 Warp 外观异常 | 实际启动文件、用户 desktop 覆盖、缩放、插件 | 从厂商原程序复测，撤销最近的一项应用级覆盖 |

以下日志只在本机检查。分享前去掉用户名、路径、文档标题与其他私人信息。

```bash
systemctl status display-manager.service --no-pager
journalctl -b -u gdm.service -n 80 --no-pager
journalctl --user -b -n 100 --no-pager
journalctl -b _COMM=gnome-shell -n 80 --no-pager
systemctl --user status xdg-desktop-portal.service xdg-desktop-portal-gnome.service --no-pager
gio mime application/pdf
gio mime application/vnd.openxmlformats-officedocument.wordprocessingml.document
gio mime application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
```

### 10.2 扩展故障

桌面可操作时先用扩展管理器停用最近一项。需要暂时关闭用户扩展时，先记下开关旧值，再在当前 GNOME 账户执行。

```bash
gsettings get org.gnome.shell disable-user-extensions
gsettings set org.gnome.shell disable-user-extensions true
```

若图形会话无法进入，按 `Ctrl+Alt+F3` 用**出现故障的普通账户**登录，检查 `/run/user/$(id -u)/bus` 存在后通过该用户总线设置同一开关。只在 GNOME 和对应 schema 已安装时使用。

```bash
(
  set -eu
  bus="/run/user/$(id -u)/bus"
  test -S "$bus"
  export DBUS_SESSION_BUS_ADDRESS="unix:path=$bus"
  gsettings set org.gnome.shell disable-user-extensions true
  gsettings get org.gnome.shell disable-user-extensions
)
```

正常返回登录界面再登录。若仍出错，保留日志并回 COSMIC。稳定后先禁用具体故障项，再把总开关恢复为之前的值。不要删除整个 dconf 数据库。要恢复单项配置，先看备份中对应节和键，用 `gsettings set` 逐个恢复。若原键未设值，才对该键使用 `gsettings reset`。不要把整个历史配置导入另一主版本。

### 10.3 回到 COSMIC

1. **只切桌面时**，保存工作、注销，在 GDM 的齿轮中选 COSMIC。可以保留 GNOME 软件包。检查原快捷键、输入法、显示缩放和锁屏。
2. **恢复个人改动时**，按记录撤销本次新增的服务条件、GNOME 专用自启动条目和键盘调整，只恢复之前启用的维护任务。若继续双桌面共存，保留已验证的隔离规则。不要把配置目录整份覆盖回去。
3. **需要恢复原登录界面时**，确认 `cosmic-greeter` 与 `cosmic-session` 还在，先退出图形会话，再在文本终端执行下列命令，选择 **cosmic-greeter**。若本次没有切到 GDM，跳过此步。

```bash
dpkg-query -W cosmic-greeter cosmic-session
sudo dpkg-reconfigure cosmic-greeter
cat /etc/X11/default-display-manager
readlink -f /etc/systemd/system/display-manager.service
```

预期恢复为 `/usr/bin/cosmic-greeter` 和 `cosmic-greeter.service`。确认一致后正常重启。不要强行结束运行中的合成器，不执行整组通配符卸载或自动清理。回退的完成标准是原桌面能登录、能工作、能锁屏，并且没有新增的后台冲突。
