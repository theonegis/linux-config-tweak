# Desktop Appearance Manager · COSMIC 桌面外观管理器

本目录保留现有 DAM 配置、策略、命令行和任务清单，供已部署的组件使用。后续 COSMIC 专用功能统一在 [cosmic-extensions](https://github.com/theonegis/cosmic-extensions) 维护，通用配置留在本仓库。详见[仓库分工](../AGENTS.md#仓库分工)。

Rust + GTK 4 [图形界面与安装步骤](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam) 位于扩展仓库。已完整安装 DAM 时可先在本目录执行 `./install.sh --hub-only` 更新接口，再安装图形界面。首次部署请用 `./install.sh`。

在应用网格搜索「DAM」或运行 `dam gui`。按需工具、常驻功能、自动维护和源码补丁共用原有命令，按页查询。桌面组件保留卡片布局。顶栏组件只更新目标分区，遇到无法识别的配置会停止。应用适配页按应用显示支持的操作。WPS 各组件共用选项主题和光标开关，完全退出 WPS 再启动生效。暂停专项维护会保留已有设置。

关闭管理器后，原有用户服务继续运行。运行 `dam tui` 可使用终端界面。

总览页检查外观与输入配置，应用页扫描程序，维护页查询任务状态，记录页只读取已有记录。按 R 刷新当前页。维护页复用当次巡检结果，确认修复前重新检查。定时检查与文件变化检测共用任务清单，保留各自的开关。

## 常驻面板和构建

`dam tasks` 同时列出 `grid`（应用网格）、`light`（Search Light）和 `switcher`。例如 `dam logs grid` 可以查看网格的启动日志。直接管理已有的用户服务，保留各自的快捷键和配置。新图形界面使用 Rust，安装和自动维护统一使用 Release 构建。开发测试可以单独使用调试版。

## 终端操作

| 页面 | 操作 |
| --- | --- |
| 总览 | 查看实际配置与目标值。S 扫描，B 备份，R 刷新 |
| 应用 | / 搜索，Enter 看启动参数，A 适配，W 或 X 选择 Wayland 或 X11，U 撤销，I 忽略或恢复 |
| 维护 | Enter 触发任务，L 看日志，T 切换自动维护 |
| 记录 | 查看最近发现、适配和跳过的原因 |

用 Tab 或数字 1–4 切页，方向键移动，Esc 返回，Q 退出。应用适配在从桌面启动器重新启动后生效。已有进程和直接从命令行运行的程序不受启动项参数影响。

## 自动适配范围

本机桌面和登录界面统一使用 OPPO Sans（Regular、Medium、Bold），英文、汉字和数字共用同一字体家族。等宽字体继续使用 Maple Mono NF CN。微信保留独立的表情字体规则。系统和 Status Hub 的字体配置沿用文件名 51-inter-display-oppo.conf，以兼容已有安装和监控路径。配置内容已统一使用 OPPO Sans。


首次扫描只登记现有应用。之后监听 dpkg 状态、应用目录、Flatpak 导出和个人配置变化，登录后和每 30 分钟补扫。后台扫描仅在 COSMIC 会话运行。同一账户的其他桌面也可能读取已生成的用户启动项。

扫描读取常用应用目录顶层可见的 .desktop 文件和本地程序特征，不启动应用。识别 GTK、Qt、Electron、GPUI 后，按配置加入 Fontconfig、光标参数，尝试匹配 Colloid 图标。GPUI 额外设置 X11 缩放倍率。默认保留原显示后端。只有识别出的 GTK、Qt、Electron 支持手动选择后端。

Flatpak 沿用本机已有共享字体和主题配置。保留专用启动项、D-Bus 激活以及已有定制参数。未识别的新应用留在「待确认」，后续扫描会重试。自绘文字、内置字体、沙箱限制或应用特有的窗口装饰仍可能需要专用规则。总览检查配置，无法判断应用内部每个控件的最终效果。

系统应用使用同名用户启动项覆盖，原本就在用户目录的新增启动项先备份再修改。检测到用户或安装器修改了托管文件时停止覆盖。撤销会移除管理器生成的覆盖或恢复原文件，并忽略该应用，直至手动适配或恢复后再扫描。忽略只控制通用适配。

## 系统监视器的应用图标

在使用 Colloid 的 COSMIC 会话中，`~/.local/bin/cosmic-monitor` 每次启动时检查系统启动项。绝对路径的 XPM 优先匹配同名主题图标，再尝试去掉数字版本号。24 像素托盘图标与应用同名时，使用已验证指向同一应用图案的 `colloid-…-app` 别名。缺少图标字段时按桌面 ID、名称末段和应用类别依次查找。

临时条目位于 `$XDG_RUNTIME_DIR/dam-monitor-icons/applications`，只给启动的监视器进程设置数据搜索路径。源文件、菜单、托盘和系统程序都保留原样。软件包改用正常图标后，下次启动会停止补充该条目。直接运行 `/usr/bin/cosmic-monitor` 可对照原版，移走用户级同名脚本即可回退。

## Bennu 文件管理器

[Bennu 的 .hidden 补丁](bennu/README.md)随 DAM 一起安装。本机已有 Bennu 时，首次安装此任务会启用软件包监听和定时补查。更新后先在隔离桌面实测官方版。原生支持时自动暂停补丁并使用系统版，后续版本失去支持时恢复构建。输入不匹配或编译失败时使用系统版。可用 `dam run bennu` 手动检查、`dam logs bennu` 查看日志、`dam disable bennu` 暂停自动检查。

## 安装与维护

在本机 COSMIC 普通用户会话执行，依赖 Python 3.11+、curses、systemd 用户服务、fontconfig、desktop-file-utils、rsync、C 编译器、pkg-config、wayland-scanner、Wayland 开发文件和 wayland-protocols。

```sh
cd ~/Developer/linux-config-tweak/cosmic
./install.sh
dam status
dam tasks
```

重复安装会刷新程序副本并启用扫描，保留个人配置。运行中的 TUI 需重新打开。调整通用规则请编辑 `~/.config/desktop-appearance-manager/profile.toml`，再执行 `dam scan`。仓库中的 profile.toml 是初始模板。此配置不会安装字体或改写整个桌面主题。

维护页直接管理本机已有的 Colloid、WowType、Warp、微信、通知弹窗、Tabler 顶栏图标（含 Wi-Fi 和通知历史）、COSMIC 面板、触控板手势和输入法状态记忆服务。它们沿用各自的触发器和日志。启用状态不代表上次编译成功。可用 `dam run warp` 触发检查，用 `dam logs warp` 查看结果。

`maintenance/scripts` 与 `maintenance/systemd` 保存本机维护源码和服务快照，部分路径以 `@HOME@` 表示。用户安装脚本会部署管理器、用户策略、巡检、快捷键与窗口切换，不覆盖这些独立构建任务。迁移到新机器还需另行准备原服务、补丁构建环境、字体、主题资源及依赖。

### 工作区总览

按 [工作区预览补丁说明](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-icon-fix) 安装图标和 12 像素圆角修复。把窗口拖到顶部最后一张空白缩略图，COSMIC 会补充新的空白工作区。图钉仍用于保留空工作区。

工作区预览包更新后，DAM 的 `workspaces` 任务校验发行版源包、测试和安装 Release 版。每 6 小时补查一次。可用 `dam run workspaces` 手动检查、`dam logs workspaces` 查看日志，或用 `dam disable workspaces` 暂停维护。系统版本不匹配时启动器回退原版。重建不会修改工作区配置，下次启动总览进程时加载新版本。

### 顶栏隐私指示器

按 [cosmic-privacy 安装说明](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-privacy) 部署小程序及用户服务。首次安装将图标放在顶栏中央的天气组件之后。空闲时从 DAM 的「常驻功能 → 隐私活动」打开设置可查看最近记录和已有的 Portal 授权。

DAM 跟踪面板、PipeWire、WirePlumber、Portal、systemd 和 Flatpak 的版本。软件包变化后自动检查，每 6 小时补查一次。构建任务使用已安装的源码及本地 Cargo 缓存，测试 Release 版并检查动态库，通过后才替换程序。维护过程中保留顶栏布局。

用 `dam run privacy` 手动检查，`dam logs privacy` 查看结果。`dam disable privacy` 和 `dam enable privacy` 只控制自动维护。隐私组件通过 PipeWire、V4L2 和 Portal 识别活动。绕过这些接口的截图和模拟输入可能无法检测。

### 顶栏输入法图标和 WPS 候选窗

Fcitx 5 的[用户级托盘补丁](maintenance/scripts/cosmic-wowtype-settings/)为 WowType 中文、英文和美式键盘显示「中」「A」「US」。切换面板明暗后，WowType 维护任务更新三枚 SVG 并刷新托盘缓存。可用 `dam run wowtype` 重新发布图标。图标不可用时沿用输入法原来的文字标识。

维护页的「Fcitx 5 托盘补丁」和「WPS 输入法候选窗」分别维护两个模块。软件包安装完成后，DAM 按本机版本从 APT 获取源码和缺少的开发文件，编译、校验并安装用户插件。每 6 小时补查一次。已有模块校验通过且构建输入未变化时跳过下载和编译。更新不会打断当前输入，下次登录通过启动器加载匹配版本。两个模块独立校验，某项缺失或校验失败时，该项使用系统版本。

用 `dam patches` 查看下次启动将使用的模块，`dam logs fcitx-tray` 查看构建日志，`dam run fcitx-tray` 手动补查。可通过 `dam disable fcitx-tray` 暂停自动构建，`dam enable fcitx-tray` 恢复。重新安装 DAM 会保留已暂停的开关。

已使用 [WPS 候选窗启动器](../wps-office/README.md#wowtype-候选窗缩放) 的用户运行 `./install.sh` 后，DAM 会将旧版模块迁移到用户目录中的版本子目录。首次成功构建后才清理已知的旧版模块。用 `dam logs fcitx-wps` 查看日志，`dam run fcitx-wps` 手动检查。用 `dam disable fcitx-wps` 暂停，`dam enable fcitx-wps` 恢复。需要启用对应发行版的 APT 源码仓库。

## 软件包更新与补丁状态

用 `dam patches` 只读查看合成器、面板、文件窗口、桌面图标及 Bennu 的构建记录。它会检查安装包、配方、二进制和启动开关。此处显示下一次启动会使用的版本，已打开的窗口不会切换。用 `dam logs drag` 查看独立的触控板原版对照。

用户会话由 `dam-packages.path` 统一监听 dpkg。短时任务等待状态文件稳定，读取一次软件包清单，只有输入改变时才更新对应的构建标记。合成器包也影响触控板，cosmic-applets 由 Tabler 统一处理网络图标和通知历史。标记由各自已启用的路径单元接收，暂停的任务不会因此启动。独立的程序文件、配置及 Flatpak 监听仍然生效。扫描和策略任务接收通用标记，保留同版本重装和新应用适配。登录和定时检查继续兜底，耗时任务沿用共享构建锁。系统级登录与硬件维护仍由系统服务管理。

在本机迁移时先装新版 DAM 的单元和命令，再同步 cosmic-auto-build。独立维护脚本仍需单独部署。安装器只接管内容匹配的旧监听模板。可用 `systemctl --user status dam-packages.path` 检查入口，用 `journalctl --user -u dam-packages.service -n 20` 核对最近的软件包变化。恢复旧版时，需要把路径单元和调度程序一起回退。

## 长期维护

所有记录保存在 `~/.local/state/desktop-appearance-manager/`。清单、恢复点、报告和测试画面均留在本机。请勿将该目录提交到公开仓库。

| 命令 | 作用 |
| --- | --- |
| `dam inventory` | 更新 reports/inventory.md 和 inventory.json，列出受管文件、摘要、权限、任务、补丁、软件包及只读参考项 |
| `dam snapshot` | 生成清单和用户恢复点。恢复内容与上次相同时复用编号，文件按 SHA-256 去重 |
| `dam snapshots` | 列出本机恢复点，包括实际恢复前自动生成的撤销点 |
| `dam restore 编号` | 校验快照和路径，预览即将恢复的文件。加 `--apply` 才会写入 |
| `dam restore 编号 --config-only` | 仅处理用户配置和登记信息，可跨软件包版本使用 |
| `dam restore 编号 --triggers` | 额外比较用户级路径、定时任务的持久开关。执行后在下次登录生效 |
| `dam report` | 写入 reports/latest.md 及同名 JSON，记录升级前后版本、构建结果、视觉对照与维护状态 |
| `dam visual` | 在临时 HOME、私有 D-Bus 和 Xvfb 中运行六组视觉对照，差异图在 visual/运行编号/diff |
| `dam archive` | 刷新报告并保存符合条件的旧修复及判定依据 |

### 升级和归档

相关包变化、包检查失败和构建结束（成功或失败）由 dam-report.path 合并触发 dam-report.service。终端的定期核对在产物和结果均未变化时跳过报告。归档请求复用这次核验。核验期间收到的构建结果会触发下一轮。报告记录下次启动的候选程序，当前运行中的程序不受影响。版本或核心状态变化会留下带时间戳的历史报告。视觉对照使用定制的合成器、桌面图标、Switcher、Search Light 的 Rust 浮层和应用背景模糊设置程序。检测到这些程序变化时提示重测，完整测试按需运行。

首次安装新版 cosmic-auto-build 后，用 `dam visual --baseline` 显式建立基准。之后直接用 `dam visual` 做比较。确认界面变化符合预期后，才用 --baseline 切换基准。上次成功的图片仍留在原目录中。测试失败不会替换基准。

dam-performance.service 利用现有登录后和每六小时的巡检执行归档。要求同一补丁、相同使用方，在两个不同软件包版本中都已由源码或行为测试确认上游接管。构建尚未完成时挂起判定，手动停用、单纯未启用的规则及个人功能不进入归档。符合条件的修复按内容保存到 archive/，保留原配方供以后版本出现回归时自动重试。归档不会卸载运行程序、移走源码或修改仓库。

### 恢复范围

恢复点包含 DAM 维护的用户配置、组件布局、启动项、程序、补丁、构建记录及用户服务文件。首次可能需要数 GB 可用空间。对象由多个恢复点共享，请勿直接删除对象目录。文件内容和校验记录预检通过后才写入，执行前保存本次涉及文件的旧内容。受管的禁用开关可恢复到未创建状态，新出现的无关文件会保留。系统软件包版本变化后，完整恢复会停止，保留个人设置可用 --config-only，二进制使用当前包的正常构建流程。

系统级登录、硬件、字体配置和符号链接作为只读参考。恢复不会修改系统软件包、用户文档、其他应用数据或会话中的活动窗口。--triggers 只调整可明确识别的用户路径和定时器开关，不会启动或停止桌面服务。原来的 `dam backup` 继续生成轻量配置压缩包。手动导出只收录当前配置、维护文件及卸载所需的原始启动项，跳过历史调试备份。

## 回退与验证

```sh
dam backup
dam apps
dam undo BiliMusic
dam resume BiliMusic
dam scan
dam disable scan
dam enable scan
```

以上为独立操作示例。应用 ID 使用 dam apps 第一列。暂停扫描会保留已应用的设置。要移除管理器，先暂停扫描并逐个撤销已适配项，再移除管理器的命令链接、程序目录、菜单项和 dam-scan 单元。其他维护服务独立运行。

状态与原始启动项在 `~/.local/state/desktop-appearance-manager/`。backups 下的压缩包只包含选定配置、启动项和脚本，路径相对于主目录。恢复前先解压到临时目录比对，按需还原文件。不要用它替代完整系统备份。

在 cosmic 目录运行 `python3 -B -m unittest discover -s tests` 和 `bash tests/manual.sh`，可在临时目录验证扫描及回退。

## MateBook 触摸板维护

在维护页选择「打字防误触」或「触控板固件探测」。Enter 立即检查，L 查看日志，T 暂停或恢复。也可用 `dam run dwt`、`dam logs goodixtp`、`dam disable dwt` 和 `dam enable dwt`。暂停只停止后续维护，保留现有设置。系统任务需要管理员认证，自动运行不需要重复认证。

- `dwt` 随普通用户的 `./install.sh` 安装。默认由 COSMIC 保存防误触设置。安装脚本保留已有开关，启用后仅在关联文件变化时检查，不再启动半小时定时器。只更新 COSMIC 的 disable_while_typing 字段，个人配置缺失时以当前发行版默认值为基础。上次修改前的文件保存在 ~/.local/state/desktop-appearance-manager/backup/input_touchpad.previous。要长期关闭防误触，先暂停该任务。
- `goodixtp` 用于 GXTP7863 固件探测导致的 I²C 超时。单独运行 `sudo ./system/install.sh` 安装或更新系统部分。系统服务在 fwupd 启动前、配置文件变化后、开机后和每 6 小时检查 DisabledPlugins，保留其他选项。若需要改写，原文件保存在 /var/lib/dam-goodixtp/previous.conf，仅管理员可读。用户备份不含固件服务的私密配置。
- 固件维护只保证磁盘配置，管理器总览检查上次成功验证的文件标记。不会强制重启正在运行的 fwupd，避免打断更新。该插件负责的 Goodix 触控板无法通过它更新固件，其他固件插件及 I²C 节能保持原样。若上游修复了探测问题，可先执行 `dam disable goodixtp`，再由管理员从 /etc/fwupd/fwupd.conf 的 DisabledPlugins 列表中移除 goodixtp，待 fwupd 下次启动生效。
- 如要移除管理器，先暂停这两项任务，并分别清理 dam-dwt 用户单元和 dam-goodixtp 系统单元。系统脚本位于 /usr/local/lib/desktop-appearance-manager/goodixtp.py，不从用户目录加载代码。

## 系统快捷键

打开 DAM → 快捷键，点「更改」按组选择动作或禁用。「应用启动」可逐键更改目标程序，保留其他自定义命令。点「应用方案」只设置下表前四组，也可以执行 `dam hub keys all recommended`。已安装 DAM 的用户先用 `./install.sh --hub-only` 更新接口，再更新图形界面。新安装的初始清单已包含这 22 个绑定。已有个人清单不会在安装时被覆盖。

这些操作直接使用 COSMIC 的原生动作。屏幕按显示设置中的相对位置选择，指定方向没有相邻屏幕则不移动。工作区从数字 0 开始索引，按 9 切到第 10 个工作区。目标不存在时保持原位，不会自动新建或固定工作区。Super+Ctrl+方向键原有的工作区切换仍可通过四指横滑及 Super+Ctrl+H/L 实现。Super+Shift+数字键保持原样。

设置会同时更新个人清单与 COSMIC 的用户快捷键。仅编辑选定的组合，遇到不属于可选动作的自定义命令时停止。更新不会改变自动维护开关。

在维护页选择「系统快捷键」，或使用 `dam run shortcuts` 和 `dam logs shortcuts`。总览按个人清单显示匹配数量。Super+Q、Super+M 和 Super+T 沿用系统默认值。检查不会模拟按键、截图或启动应用。

| 快捷键 | 功能 |
| --- | --- |
| Super + Ctrl + 方向键 | 光标和焦点切到相邻屏幕，窗口不动（SwitchOutput） |
| Super + Alt + 方向键 | 仅将当前窗口送到相邻屏幕（SendToOutput） |
| Ctrl + Alt + 方向键 | 当前窗口和光标一起切到相邻屏幕（MoveToOutput） |
| Super + 0–9 | 第 1–10 个工作区（Workspace） |
| 单按 Super、Super + / | 禁用 |
| Super + Space | 自定义 Launcher（App Grid） |
| Alt + Space | 自定义 Search Light |
| Super + Q / H / M | 关闭当前窗口 / 最小化 / 最大化或恢复 |
| Ctrl + Space | Fcitx 5 切换输入法，保留 Caps 短按映射 |
| Super + E / A / B | Bennu 文件管理器 / 工作区概览 / Google Chrome |
| Super + Enter / T | Warp（沿用 Wayland 与动态圆角脚本）/ COSMIC 终端 |
| Super + I / Tab | 系统设置 / 打开应用切换器 |
| Alt + Tab | 安装 Switcher 后显示窗口预览，否则按固定顺序切换 |
| Super + S | 交互式截图 |
| Super + Ctrl + S / Super + Alt + S | 当前屏幕截图 / 当前窗口截图 |

Super+E 使用 `bennu --show`，未运行时启动，已有窗口时将其带到前台。Super+Enter 沿用个人 Warp 启动器。新系统需单独安装 Bennu、Warp、Chrome、App Grid 和 Search Light。Ctrl+Space 由 Fcitx 5 处理，DAM 在快捷键页只显示状态，不注册同名 COSMIC 动作。

其他快捷键在 COSMIC 设置中管理。安装脚本保留现有的维护开关，不再自动启用或执行恢复。手动运行 `dam run shortcuts` 会把个人清单应用到桌面。维护仅合并清单中的组合键，保留其他绑定。无法识别的格式或重复组合键会停止写入，检查日志后再处理。上次合并前的配置保存在 ~/.local/state/desktop-appearance-manager/backup/shortcuts.previous。Super+Ctrl+S 截取屏幕，Super+Alt+S 截取当前窗口。两者都在图片目录的 Screenshots 下保存 PNG，并用 wl-clipboard 的 wl-copy 复制同一份图像。复制失败时保留文件并提示。安装时只升级已知的旧版截图脚本和它的恢复副本，保留本机已有的截图后端和其他自定义版本。其他程序仍需单独安装。

仓库中的 shortcuts.ron 是初始清单，@HOME@ 在合并时替换为个人目录。要调整托管组合键，请编辑 ~/.config/desktop-appearance-manager/shortcuts.ron。若曾开启维护，先用 `dam disable shortcuts` 暂停，再修改 COSMIC 设置。需要长期自动恢复时，再同步清单并执行 `dam enable shortcuts`。从清单移除某一项只停止维护它，不删除 COSMIC 中的现有绑定。Caps 长短按、输入法内部键位和触摸板手势不属于 COSMIC 的系统快捷键文件。

## Caps 短按与长按

维护页的「Caps 输入法切换」独立于 COSMIC 系统快捷键。沿用本机 input-remapper 2 的 Caps-WowType 预设，内置 AT Translated Set 2 keyboard 短按 Caps 发送 Ctrl+Space，长按达到 300 毫秒触发 Caps Lock。安装程序在已配置此预设的设备上启用维护。

- 登录后、配置或相关程序变更时，以及每 5 分钟检查。只在本账户的活动 COSMIC 桌面执行修复。维护 Caps 和两组窗口切换映射、该键盘的自动加载条目和 Fcitx 的 Ctrl+Space 触发键，保留其他映射。遇到重复 Caps 条目或无法解析的配置会停止写入。
- 通过 input-remapper 的 D-Bus 状态接口确认内置键盘映射运行。仅在预设或自动加载配置修复、映射未运行时，通过 D-Bus 调用 set_config_dir 和 start_injecting 加载这一个键盘的预设。加载失败会标记待重试。已运行的映射不会因定时检查而重启。接口只能报告键盘映射进程状态，不能读取当前注入的预设名称。
- `dam run caps` 立即检查，`dam logs caps` 查看日志。想改动阈值或换预设，先运行 `dam disable caps`，否则维护会恢复原设定。`dam enable caps` 恢复自动维护。暂停管理器的维护不关闭 input-remapper 本身。
- 备份在 ~/.local/state/desktop-appearance-manager/backup/caps 下。依赖已安装并可用的 input-remapper 和 Fcitx。维护不修改设备访问权限，也不重装守护进程。

## 维护范围与修复权限

在维护页选择任务，Enter 检查，L 查看日志，T 暂停或恢复。P0 和 P1 的指定字段会自动恢复，手动调整前可先用 `dam disable 任务名` 暂停。软件包状态稳定 4 秒后，按包版本和 dpkg 清单文件标识定向通知。13 项构建的依赖和命令统一在 dam/recipes.py 中声明。快捷键和打字防误触仅监听关联文件，其他任务保留各自复查周期。补丁任务有独立的编译周期。触发维护时不会强行退出应用、重启合成器或注销。登录语言、部分环境变量和正在运行的程序需要重新登录或重新启动应用才能体现改变。

| 任务 | 范围 |
| --- | --- |
| fonts、cursor、theme | COSMIC 和 GTK 字体、光标、Colloid 明暗主题、12 px 卡片圆角（普通窗口为 16 px）、旧版 CosmicTk 字体链接、三指拖动启动入口 |
| flatpak | 全局 Fontconfig、已有 GTK 只读共享和 Status Hub 字体兼容 |
| app-profiles | 保留桌面文件其他字段，修复 QQ、腾讯会议、ChatGPT、Aurora PDF 启动参数和 WordCraft 的 displayServer。腾讯会议优先使用原生 Wayland，保留会议链接参数，缺少 Wayland 环境或插件时回退到厂商脚本 |
| terminal | Maple Mono NF CN、Wayland、菜单补丁和本机二进制缓存。包版本变化后通过 APT 取对应源码，使用 Rust stable 和源码包内的依赖编译。若上游接口改变，将保留原文件并记录失败 |
| fcitx | 开机启动、Qt 与 XMODIFIERS、英文及 WowType 顺序、按应用共享输入状态。保留额外输入法。若 WPS 已将 D-Bus 指向可执行的 fcitx5-wps，登录也使用相同入口。其他自定义登录命令保持原样 |
| memory | 新应用默认英文，同一应用的多个窗口共享状态。匿名 Wayland 输入框按 COSMIC 应用标识记忆，输入框稍晚获得焦点也会重试。关闭应用最后一个窗口或重启服务会清空相应记忆。可用 `dam logs memory` 查看应用标识和输入法变化 |
| session | COSMIC 中文优先、个人账户语言、Zsh 英文消息和关机终端日志转发。不会自动修改默认 Shell 或插件 |
| greeter | 本机登录主题、头像文件、系统 Fontconfig、缺失的字体与光标文件。开机和软件包变化后检查，每 6 小时复查 |
| greeter-us | [登录及锁屏 US 标签](system/greeter-us/README.md)。单独安装系统组件后，在软件包更新、开机和每 6 小时检查，校验不匹配时自动使用发行版程序 |

用户资源快照位于 ~/.local/state/desktop-appearance-manager/resources，写入前的旧文件位于同目录上一级的 backup/policy 下。头像和系统资源单独保存在 /var/lib/dam-appearance。不要把私人备份或二进制缓存提交到仓库。安装系统外观和手动修复组件使用 `sudo ./system/install-appearance.sh`，仅针对这台机器的账户和目录。更换设备前需调整账户、设备及源的基线，重新核对主题资源。

### P2 只巡检

shell、boot、mirrors 在文件变化时、登录后及每 6 小时检查。异常会出现在总览与维护页，并发送桌面通知。同一异常 24 小时内最多提醒一次。Enter 只检查，F 进入该项修复确认，按 Y 才会执行。命令行可使用 `dam audit boot` 检查或 `dam fix boot` 进入确认，shell 和 mirrors 同理。非交互输入不能确认。系统级修复另需管理员认证。正常时不会写入被检查的项目。

- shell 检查登录 Shell、Zimfw 加载代码与 zsh-autocomplete、zsh-autosuggestions 的配置和本地文件。
- boot 检查 systemd-boot 的 EFI 默认项和超时变量，目标是 pop_os-current.conf 和隐藏菜单。不会删除其他启动项。
- mirrors 只比对 Ubuntu 主源 system.sources，不接管第三方源。修复前检查 resolute 代号并备份原文件，跨发行版升级后应重新核对源配置。

### 精简重复维护

网络图标和通知历史由 `tabler` 一次构建，通知弹窗由 `notifications` 单独维护。窗口预览和应用切换统一使用 `switcher`。首次安装请同时安装下文的 COSMIC Switcher，它提供快捷键使用的 `dam-window-picker` 入口。系统快捷键和防误触也可以分别用 `dam disable shortcuts`、`dam disable dwt` 停止自动恢复，已写入的个人设置继续生效。

新版 DAM 与 cosmic-auto-build 同时部署后，创建 `~/.config/cosmic-stock-core` 再登录可诊断原版核心程序。合成器在加载触摸板库前直接进入系统版，面板、文件管理器和桌面图标使用发行版程序。移除标记并重新登录即可恢复。这个开关保留个人配置、独立扩展和输入法。

### 窗口切换

Super+Tab 在屏幕中央显示应用图标。以 COSMIC 提供的应用名称分组，每组保留最近使用的窗口。按住 Super 后用 Tab 或 Shift+Tab 正向或反向循环选择，松开 Super 切换，Esc 取消。一次最多显示 7 个图标，更多应用会随选择滚动。切换器不使用延迟确认。

单按 Super 和 Super+/ 已禁用。Super+Space 打开应用网格，Alt+Space 打开搜索。模板使用系统自带的应用库和搜索器，安装 App Grid 和 Search Light 后由各自的安装器写入个人清单和桌面映射。Ctrl+Tab 留给应用。接入 [COSMIC Switcher](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-switcher) 后，Alt+Tab 跨工作区预览窗口，画面等比居中放入统一的 16∶9 圆角底板，四边至少留 8 个逻辑像素。Super+Tab 按应用图标分组。

DAM 维护页的 `switcher` 管理已有的 `cosmic-switcher.service`，`window` 管理四指下滑最小化窗口的 `dam-window.service`，`drag` 负责触控板手势补丁的构建和核验。用 `dam tasks` 查看状态，用 `dam logs switcher`、`dam logs window` 或 `dam logs drag` 分别查看日志。暂停 Switcher 的登录自启后，按快捷键仍可按需启动该服务。

本机触控板保留三指拖动。在「设置 → 桌面 → 工作区 → 工作区方向」选择「水平」，总览缩略图位于顶部。四指左右滑动由 COSMIC 切换工作区，上滑打开总览，下滑通过 `dam-window.service` 最小化焦点窗口。五指向内捏合打开自定义 Launcher（Super+Space），向外张开显示桌面（Super+D）。五指间距变化至少 20% 时，松手触发一次。更新手势库后注销再登录生效。已有 DAM 安装可按[手势维护说明](maintenance/scripts/cosmic-local-build/README.md)单独升级。

内置键盘的左 Alt+Tab 和左 Super+Tab 经 input-remapper 转为 F17、F18。本机 XKB 分别将这两个键解析为 XF86Launch8、XF86Launch9。左 Super 单独按下仍传递原键。使用过组合键后，input-remapper 会在实际松开左 Super 时发出 F16（XF86Launch7）确认，避免输入法焦点变更时提前确认。单按 Tab 和 Ctrl+Tab 不映射。安装新版 Switcher 后，左 Alt 松开时使用 F15（XF86Launch6）提交窗口选择。移除时先暂停 caps 和 keyboards 维护，恢复 Caps-WowType.json 里原来的映射并重新加载预设，再移除快捷键清单和 COSMIC custom 中相应的 XF86Launch 内部绑定。

移除前请按需停用 dam-policy@、dam-audit@、dam-window 和 dam-greeter 对应服务与触发器，并从托管清单和个人快捷键中移除 Alt+Tab 覆盖。仅停止维护不会自动回滚外观。


### 外接键盘映射

维护页的「外接键盘映射」在登录、设备热插拔、快捷键或 input-remapper 更新时检查 USB 和蓝牙键盘，另每 15 分钟复查。左右 Super 键按实际设备能力启用，Tab 正向循环，Shift+Tab 反向循环，松开 Super 确认，Esc 取消。沿用内置键盘的 F18 和 F16 信号，按键盘和左右键分别保存状态。

外接键盘与内置键盘共用以下规则。短按 Caps 发送 Ctrl+Space 切换输入法，按住达到 300 毫秒触发 Caps Lock。左 Alt+Tab 用 F17 直接循环所有窗口。右 Alt 保留原有用途，方便使用 AltGr。按实际支持的按键生成映射，没有 Super 键的键盘也可以使用 Caps 和左 Alt+Tab。

- 通过 sysfs 识别键盘能力，调用 input-remapper 的系统服务。无需加入 input 组。桌面管理器不读取按键流。
- 每台键盘使用单独的 DAM-SuperTab-*.json 预设。已有自动加载预设时，复制其无冲突的映射。若原来已设置单独的 Caps 或左 Alt+Tab，只在生成的副本中替换这两项。原预设与 config.json 保持原样。已有 Super、单独 Tab、单独左 Alt 或包含 Caps 的其他组合键映射或首次发现未知手动预设时保留原配置，请查看日志。
- 用 `dam status` 查看已接入键盘的匹配数量。用 `dam run keyboards` 立即检查，`dam logs keyboards` 查看日志。状态基于生成文件、设备和服务状态，input-remapper 无法返回当前注入的预设名称。
- `dam disable keyboards` 暂停维护。若需撤销当前映射，暂停后重新连接外接键盘，或在 input-remapper 里切回原预设。`dam enable keyboards` 恢复维护。


### 独立应用网格

本机按 Super+Space 或点击顶栏「应用程序」打开 [COSMIC App Grid](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-app-grid)。面板在屏幕中央显示 10 列图标，最大高度为屏幕的 80%。输入应用名或拼音筛选，长名称悬停时原位展开。Esc 或点击外部直接退出。

个人清单模板默认使用原版应用库。独立网格安装器会把 Super+Space 绑定更新到 DAM 个人清单和 COSMIC 自定义映射，并更新现有的个人顶栏按钮。运行该项目的 `./install.py restore` 恢复原版入口。两种入口都保留其他组合键及原版分组配置。

## 登录界面启动优化

安装过系统级 DAM 登录外观和 US 标签补丁时，可用[登录优化升级流程](system/greeter-us/README.md#已安装-dam-时升级登录性能)更新编译参数、启用登录专用字体、合并早期外观检查并并行校验程序。登录壁纸和认证配置保持不变。用 `system/greeter-us/boot-times.py` 查看启动阶段计时，最终以冷启动时密码框首次出现为准。

## 后台效率与性能巡检

- 使用 `dam inspect-performance` 只读检查同步目录中常见的构建缓存、内核传感器日志、前台调度、启动、ChatGPT 渲染和电源。记录目录类型与计数，不记录文件名、账户或服务器信息。
- `dam run performance` 会核对用户级 systemd 配置并记录检测结果。`dam logs performance` 查看日志。登录后、每六小时及调度文件或相关包变更后自动运行。暂停此任务会停止修复调度配置，已安装的调度规则继续有效。
- 编译任务通过 flock 串行化。启动时在三个逻辑 CPU 上调度，CPU 配额合计 250%，后台 I/O 优先级设为 idle。保留原构建签名及各自校验逻辑，部分构建脚本可以创建更多等待运行的线程。登录界面使用 system/greeter-us/70-dam-performance.conf 和只读锁文件 /usr/local/lib/desktop-appearance-manager/build.lock，由管理员安装。未安装共享锁时用户任务共用当前会话的锁。
- 七项策略共享三组定时和文件任务。定时与文件事件按单项去重，仅跳过两分钟内已成功检查且输入未变的项目。失败后仍会重试，暂停和手动运行保持独立。查看分组日志可运行 `journalctl --user -u 'dam-batch@*' -u 'dam-events@*'`。键盘依靠 /dev/input 变化触发，并每 15 分钟核对。维护脚本不会修改同步过滤、BIOS、图形驱动或电源模式。
- 应用目录和 Flatpak 变更由 dam-events@scan 等待文件与包管理器稳定后启动 dam-scan，保留 unite-app-icons 的安装后步骤。运行期间再次变化会补扫。定时保底只在两分钟内已成功扫描且输入未变时跳过，手动扫描始终可执行。Colloid 维护器集中补缺和重建缓存，主题策略只在没有该维护器时补缺。
- QQ、腾讯会议和微信由 dam/app_fonts.py 生成各自的字体配置。安装时渲染模板，保留微信独立的数字与 Emoji 规则。Fcitx 行为和 Caps 热键共享文件锁，各自暂停时保留对应设置。
- Wi-Fi 刷新补丁随 cosmic-tabler-icons 的 adapt.py 编译，使用原有校验和回退机制。只合并连续的接入点变化事件，保留连接事件及独立认证路径。

### 动态电源模式

[动态电源服务](dynamic-power/README.md) 独立于 DAM，需单独安装。接电时按 CPU 持续负载在平衡和性能模式间切换，尊重手动选择。屏幕亮度超过 40% 或键盘背光超过 50% 时暂缓自动切换，避免系统切换模式时调暗背光。

### 顶栏弹窗和中文输入

`cosmic-local-build@panel` 维护 COSMIC 面板的 Wayland 中文输入和弹窗首帧。先安装相邻仓库的 [COSMIC Panel IME](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-panel-ime)，再按 [COSMIC Auto Build](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-auto-build) 的说明同步补丁。系统包变更会触发检查，另有登录后的错峰检查和每六小时的补查。用 `dam run panel` 立即检查，`dam logs panel` 查看结果。成功后在面板下次启动时加载，维护不会主动重载面板或清空通知。失败时下次启动使用系统面板并等待重试。

### 合成器与用户扩展

`dam patches` 中的 `cosmic-comp` 只维护 `snap-size.patch` 和 `workspace-cube.patch`，分别处理最大化转分屏尺寸重试和横向工作区立体切换。更新 [cosmic-auto-build](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-auto-build) 后执行 `dam run comp`，核验成功再重新登录。日常更新不额外复制旧程序。构建失败时系统原版仍然可用。

应用网格、搜索和切换器通过客户端接口请求磨砂，强度跟随系统主题。切换器复用窗口事件恢复最大化。Wayland 客户端不能任意改变其他窗口的透明度、坐标和尺寸。自绘阴影、窗口描边和标题栏沿用系统与应用协商的效果，取消微信和 WPS 的合成器特例。

先安装 [Colloid-Tabler](../colloid-tabler-icons/)，新装 DAM 时自动选择已安装的主题。已有安装在 `~/.config/desktop-appearance-manager/profile.toml` 的 `[appearance]` 下设置 `icons = "Colloid-Tabler"`，再执行 `dam maintain-policy theme`。保留 Colloid 作为父主题。

### 官方支持后的补丁管理

`dam patches` 查看当前决定，`dam report` 生成本机报告。检测以已安装包、官方程序或同版本官方源码为准。停用只改变选用的程序或补丁，保留补丁源码。更新后按新版本重新判定，退化时重新走补丁的校验和构建流程。构建失败不会强行套用旧二进制。

| 项目 | 判定依据与保留内容 |
| --- | --- |
| COSMIC 合成器、面板、文件管理器 | 由 cosmic-auto-build 逐个检查正反向补丁，文件默认打开方式另有行为测试。不同写法的等效修复不一定能识别 |
| Bennu | 在独立桌面验证隐藏规则、显示隐藏文件和实时重读 |
| COSMIC Terminal | 在临时 HOME、私有 D-Bus、Xvfb 和 Wayland 下启动原版与 Fcitx。确认键盘已由输入法接管，点击文件菜单新建标签，核实第二个 shell。识别不到菜单会留待重试，保留字体和启动参数 |
| 微信 | HarfBuzz 验证独立数字、十个键帽和 Emoji 组合。只有官方字体满足要求且 Fontconfig 匹配通过，才停止引用私有 Emoji 字体。保留中文、英文和输入法配置。此项不推测闭源编辑器内部行为 |
| 通知和通知历史 | 对照同版本源码逐项处理正文、富文本、中文字体与圆角。所有目标已满足时独立组件直接使用发行版。Tabler 仍构建其他图标。遇到无法匹配的结构停止发布 |
| 触控板手势 | `drag` 分别验证三指拖动和五指捏合，仅应用仍需要的补丁。四指横滑切换工作区，上滑打开总览，下滑最小化当前窗口 |
| 登录及锁屏 | 系统维护器独立安装。重建前检查两个界面的调用位置，编译测试 US、美式变体和其他布局。详见 [登录组件说明](system/greeter-us/README.md) |

Warp 圆角、主题、图标、字体偏好、快捷键等继续按用户选择维护。缺少可验证的等效行为时不自动撤销。仅升级已识别的 desktop-repair 脚本，发现本地编辑会保留并提示。单独关闭的任务保持关闭。

### 电源插拔提示音

[安静电源主题](quiet-power/)只屏蔽 COSMIC 的普通电源接通和断开声。低电量拔电、低电量告警和其他声音继续由原主题提供。这个配置单独选用，不改变充电阈值或电池图标。

从本目录执行以下命令可在新账户上恢复这份配置。若已有自定义 `sound_theme`，保留原列表，仅将 `"DAM-QuietPower"` 放在第一项。

```sh
sounds="${XDG_DATA_HOME:-$HOME/.local/share}/sounds"
settings="${XDG_CONFIG_HOME:-$HOME/.config}/cosmic/com.system76.CosmicSettings/v1"
mkdir -p "$sounds" "$settings"
cp -R --update=none quiet-power/DAM-QuietPower "$sounds/"
cp --update=none quiet-power/sound_theme "$settings/sound_theme"
```

要恢复普通插拔声，从 `sound_theme` 列表中移除 `"DAM-QuietPower"`。若之前没有这个配置文件且内容仍与仓库一致，移走该文件即可恢复 COSMIC 默认设置。
