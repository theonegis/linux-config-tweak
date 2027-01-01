# 自用的Linux系统及APP优化美化

**项目约定**　所有后续改动禁止修改系统、应用和第三方依赖的上游源码。通过原生配置、公开接口和独立扩展实现定制，可以开发、编译和更新自研组件。详见[桌面定制原则](AGENTS.md#桌面定制原则)。

本仓库维护可跨桌面复用的 Linux 和应用配置，包括字体、图标主题、输入法和应用设置。COSMIC 专用的配置、快捷键、组件和扩展统一在 [cosmic-extensions](https://github.com/theonegis/cosmic-extensions) 维护。详见[仓库分工](AGENTS.md#仓库分工)。

[DAM 图形界面与后端](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam) 和 [Kvantum 的 COSMIC 适配](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-kvantum) 均在扩展仓库维护。已有安装和用户配置路径保持不变。

**[从 COSMIC 迁移到 GNOME 50](docs/gnome-migration.md)**　针对 Pop!_OS 26.04 的双桌面安装、中文输入、快捷键、悬浮顶栏与 Dock、桌面小组件、扩展选择、验收和回退。优先使用发行版原生设置和用户级扩展，不修改系统源码，不迁移五指手势和自定义隐私监测。

**[Colloid Tabler 图标主题](colloid-tabler-icons/README.md)**　沿用 Colloid 彩色图标，补充 32 枚手绘图标和 222 个 Tabler 单色图标名及 29 个同图形彩色版本。四款自研应用及补充图标统一按 56/64 比例居中，支持检查并补全子主题、重装后恢复和撤销启动项修正。

当前桌面使用 COSMIC 和 Colloid-Tabler。定制优先用公开接口与用户扩展，复用已有服务，运行时代码优先选 Rust 或 C++。常规更新只保留验证通过的版本。仓库也保留 GNOME 迁移参考和 Fedora 上的 Umbriel、Noctalia 配置。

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

## WPS Office 在 COSMIC 下的适配

[安装、效果截图与回退说明](wps-office/README.md)适用于 Linux x86-64 和 200% 缩放屏幕。当前验证的 WPS 版本为 `12.1.2.30327.AK.preread.sw`。

- 用户级启动器为文字、表格、演示和 PDF 设置 XWayland 缩放与 Fcitx5 中文输入，让自绘光标尽量跟随系统主题。
- [浅色“选项”主题](wps-office/theme/)统一了文字、表格和演示的控件间距、圆角和焦点提示，分别使用蓝、绿、橙三种强调色。[查找命令](wps-office/docs/controls.png)的输入区和放大镜共用一个边框，路径框、密码框和数值框按字体行高预留空间。
- 已逐页检查文字 15 页、[表格](wps-office/docs/spreadsheets.png) 15 页和[演示](wps-office/docs/presentation.png) 10 页。更新后完整退出 WPS 再打开即可生效。字体、段落对话框和自绘色板沿用 WPS 原有样式。
- [启动欢迎页](wps-office/README.md#启动欢迎页)单独免除窗口管理器装饰，主窗口与对话框继续使用原有规则。
- [WPS 选项主题与光标维护](wps-office/README.md#升级后维护选项主题与光标)支持升级后检查 WPS 自带的 Qt 接口，按需重新编译，保留已有的主题和光标开关。
- [WowType 候选窗插件](wps-office/README.md#wowtype-候选窗缩放)使用 Fcitx 5 的公开接口，在 X11 报告的 DPI 不超过 96 时为 WPS 绘制双倍候选窗，支持翻页和鼠标选词。其他应用继续使用原有输入界面。DAM 的 `fcitx-wps` 任务只编译和校验用户插件，无需下载或修改 Fcitx 源码，下次启动输入法时生效。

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

