# 自用的Linux系统及APP优化美化

本仓库维护可跨桌面复用的 Linux 和应用配置，包括字体、图标主题、输入法和应用设置。COSMIC 专用的配置、快捷键、组件和补丁统一在 [cosmic-extensions](https://github.com/theonegis/cosmic-extensions) 维护。详见[仓库分工](AGENTS.md#仓库分工)。

当前 [DAM 图形界面](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam) 仍依赖这里的 [DAM 配置与命令行](cosmic/)。已有安装路径不变。

**[从 COSMIC 迁移到 GNOME 50](docs/gnome-migration.md)**　针对 Pop!_OS 26.04 的双桌面安装、中文输入、快捷键、悬浮顶栏与 Dock、桌面小组件、扩展选择、验收和回退。优先使用发行版原生设置和用户级扩展，不修改系统源码，不迁移五指手势和自定义隐私监测。

**[Colloid Tabler 图标主题](colloid-tabler-icons/README.md)**　沿用 Colloid 彩色图标，补充 32 枚手绘图标和 212 个 Tabler 单色图标名。四款自研应用及补充图标统一按 56/64 比例居中，支持重装后检查、安装和撤销启动项修正。

当前桌面使用 COSMIC 和 Colloid-Tabler。定制优先用公开接口与用户扩展，复用已有服务，运行时代码优先选 Rust 或 C++。常规更新只保留验证通过的版本。仓库也保留 GNOME 迁移参考和 Fedora 上的 Umbriel、Noctalia 配置。

[DAM](cosmic/README.md) 的合成器任务只维护最大化转分屏的尺寸重试和工作区 Cube。窗口最大化记忆由切换器处理，面板磨砂由客户端请求，隐私活动使用媒体和桌面门户接口。具体限制见 [COSMIC 扩展](https://github.com/theonegis/cosmic-extensions)。

[DAM 快捷键](cosmic/README.md#系统快捷键) 支持按组自定义跨屏操作及工作区数字键，也可逐键更改应用启动目标，查看 Fcitx 5 的 Ctrl+Space 状态。使用 Super+Ctrl、Super+Alt、Ctrl+Alt 配合方向键分别移动光标、窗口或两者，Super+0 至 Super+9 对应第 1 至第 10 个已有工作区。

## 常用配置
Umbriel 中的文件管理器使用 Luciole，终端使用 Kitty，编辑器常用 Vim 和 VS Code

办公软件用过 GenOffice，也在 COSMIC 下使用 WPS Office。

输入法在 GNOME 使用 IBus + Rime，在 Umbriel 使用 Fcitx5 + WowType，系统字体喜欢苹方和 OPPO Sans

- [Umbriel 桌面配置、输入法与文件选择器](umbriel/README.md)
- [Hyprland 与 Dux 堆叠桌面配置和恢复说明](hyprland/README.md)
- [Kitty 终端配置](kitty/kitty.conf)使用 80% 不透明度。光标运动模糊着色器需要提供 `slangc` 的 `shader-slang`。编译器单独安装时，可以用 `SLANGC=/path/to/slangc kitty` 启动。
- Vim编辑器的简单配置
- 系统字体配置文件
- Umbriel下对Fcitx5 SVG主题支持在某些APP下有问题，修改启动环境可以修复
`Exec=env -u QT_IM_MODULES -u GTK_IM_MODULE QT_QPA_PLATFORM=wayland QT_IM_MODULE=text-input-unstable-v3 /usr/bin/wechat %U`

## COSMIC 桌面外观管理器

[Desktop Appearance Manager（DAM）](cosmic/README.md) 按当前页面加载数据，查看记录时跳过应用扫描和服务查询。定时检查与文件变化检测共用任务清单，仍可分别开关。

- [顶栏隐私指示器](cosmic/README.md#顶栏隐私指示器)在天气组件之后提示录音、摄像头、画面捕获和键鼠控制活动，空闲时隐藏。DAM 在相关软件包升级后校验并按需重建 Release 版。
- [顶栏输入法图标](cosmic/maintenance/scripts/cosmic-wowtype-settings/)用同一套圆角线框区分 WowType 中文「中」、英文「A」和美式键盘「US」。DAM 随面板明暗切换颜色，并在 Fcitx 5 升级后自动重编译、校验和安装匹配的托盘模块。运行中的输入法保持原样，下次登录加载新模块。
- 运行 `dam tasks` 查看应用网格、Search Light 和窗口切换器的常驻状态。窗口切换由 [Switcher](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-switcher) 负责，网络图标和通知历史由 [Tabler](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-tabler-icons) 一起维护，通知弹窗保持独立。
- `dam snapshot` 在恢复内容未变化时复用上次手动快照，恢复前的撤销点独立保留。`dam backup` 只导出仍被引用的原始启动项，跳过历史调试备份。
- [登录界面优化](cosmic/system/greeter-us/README.md#已安装-dam-时升级登录性能)通过优化用户数据解码、缩小登录字体扫描范围和合并开机初期的重复检查，减少密码框出现前的等待。锁屏和桌面继续使用各自的字体配置。可运行 `python3 cosmic/system/greeter-us/boot-times.py` 对比近期各启动阶段的耗时。

## COSMIC 手势和窗口切换

[桌面外观管理器（DAM）](cosmic/README.md) 维护[触控板手势](cosmic/maintenance/scripts/cosmic-local-build/README.md)和 [COSMIC Switcher](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-switcher)。Alt+Tab 等比预览所有工作区的窗口，Super+Tab 按应用图标切换。

- [工作区总览](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-icon-fix)的窗口预览统一使用 12 像素圆角，DAM 同时维护应用图标修复。拖到最后一个空白工作区缩略图即可自动增加工作区。
- 保留三指拖动。工作区缩略图在总览顶部横向排列，四指左右滑动切换工作区，上滑打开总览，下滑最小化当前窗口。
- 五指向内捏合打开自定义 Launcher（Super+Space），向外张开显示桌面（Super+D）。五指间距变化至少 20% 时，松手触发一次。

本机的 `GXTP7863:00 27C6:01E0 Touchpad` 曾出现第五指落下后仍被识别为四指的问题。[触点识别补丁](cosmic/maintenance/scripts/cosmic-local-build/contacts.patch) 仅在这款触控板报告触碰且恰好有五个真实触点时启用。DAM 的 `drag` 任务分别测试五指同时落下和第五指稍晚落下，再决定是否应用补丁。

已有 DAM 手势服务的机器可在仓库根目录运行 `cosmic/switch/install-gestures` 升级。注销并重新登录后，新手势库生效。用 `dam logs drag` 查看构建和测试记录。

## WPS Office 在 COSMIC 下的适配

[安装、效果截图与回退说明](wps-office/README.md)适用于 Linux x86-64 和 200% 缩放屏幕。当前验证的 WPS 版本为 `12.1.2.30327.AK.preread.sw`。

- 用户级启动器为文字、表格、演示和 PDF 设置 XWayland 缩放与 Fcitx5 中文输入，让自绘光标尽量跟随系统主题。
- [浅色“选项”主题](wps-office/theme/)统一了文字、表格和演示的控件间距、圆角和焦点提示，分别使用蓝、绿、橙三种强调色。[查找命令](wps-office/docs/controls.png)的输入区和放大镜共用一个边框，路径框、密码框和数值框按字体行高预留空间。
- 已逐页检查文字 15 页、[表格](wps-office/docs/spreadsheets.png) 15 页和[演示](wps-office/docs/presentation.png) 10 页。更新后完整退出 WPS 再打开即可生效。字体、段落对话框和自绘色板沿用 WPS 原有样式。
- [WowType 候选窗补丁](wps-office/README.md#wowtype-候选窗缩放)在 X11 报告的 DPI 不超过 96 时，将 WPS 的候选窗放大两倍，同时调整鼠标选词区域。DAM 的 `fcitx-wps` 任务在 Fcitx 5 或相关运行库升级后自动编译、校验并安装匹配版本，下次启动输入法时生效。

运行 `wps-office/verify.sh` 可在临时用户目录中验证安装和回退。基础适配由 `wps-office/install.py` 安装，候选窗首次安装见模块说明。

## 键盘映射

使用`input-remapper`把不常用的Caps按键映射为macOS的行为（因为我的主力电脑是macOS，这样可以保持行为的一致性）

MateBook 的内置键盘使用 [Caps Tap Hold](input-remapper-2/presets/AT%20Translated%20Set%202%20keyboard/Caps%20Tap%20Hold.json)。轻按发送 `Ctrl+Space`，长按切换大写锁定。恢复时把对应的预设目录复制到 `~/.config/input-remapper-2/presets/`，并把仓库 [配置](input-remapper-2/config.json) 中对应设备的 `autoload` 条目合入现有配置。

安装并启用 Input Remapper 的系统服务后，可以把[登录自启动配置](input-remapper-2/systemd/user/graphical-session.target.d/50-input-remapper-autoload.conf) 放到 `~/.config/systemd/user/graphical-session.target.d/`，然后执行 `systemctl --user daemon-reload`。它让图形登录触发 Input Remapper 软件包提供的自启动项。当前会话可用 `input-remapper-control --command autoload` 立即加载预设。

使用`input-remapper`把不常用的Caps按键映射为鼠标左键，这样按住Caps就可以做选中，拖动了，比默认的双击拖动好用一些（目前没有在这样使用）

## 风扇 / 温度控制（多机注意）

三台 Fedora 笔记本硬件不同，风扇控制不能共用一套脚本：

- **Huawei MateBook**：ACPI `TFN1`/`TFN2` → `scripts/cpu-fan-curve.py`
- **MacBook Pro（T2）**：`applesmc` + **t2fanrd** → `t2fanrd/t2fand.conf`（安装为 `/etc/t2fand.conf`）
- **Surface Laptop**：先探测本机冷却设备，再选方案（仓库暂无通用脚本）

改曲线前先确认机型和现有守护进程。详细说明、探测命令与常见误判见 [docs/fan-control.md](docs/fan-control.md)。

## MacBook Pro 休眠与 Touch Bar

休眠唤醒后 Touch Bar 变黑，是因为 `tiny-dfr` 被停掉后没有自动拉起。修复脚本与安装方式见 [docs/mbp-sleep.md](docs/mbp-sleep.md)：

```bash
sudo ./scripts/install-mbp-display-wake.sh
```

