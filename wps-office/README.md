# WPS Office 在 COSMIC 下的适配

适用于本机 Linux x86-64、WPS Office `12.1.2.30327.AK.preread.sw` 和 200% 缩放屏幕。启动器、启动欢迎页、光标、选项样式和输入法模块可以分别维护。安装脚本不改系统 Qt、WPS 安装目录、默认文件关联、桌面全局缩放或输入法配置。

![WPS 文字的浅色选项窗口](docs/preview.png)

[下拉菜单](docs/dropdown.png) · [表格选项](docs/spreadsheets.png) · [演示选项](docs/presentation.png) · [自定义功能区效果](docs/controls.png) · [WowType 输入验证](docs/wowtype-test.png)

## 一次安装

请用普通用户执行。需要已有的 WPS Office、XWayland、Fcitx5 和中文输入引擎。构建需要 Python 3.10+、g++ 和 Qt 5 开发头文件，本机用 Qt 5.15 的头文件验证。Debian 系软件包为 `qtbase5-dev`，光标补丁还需要 `libxcursor-dev libxcb1-dev libxcb-render0-dev`。使用非标准目录时，把 `QT5_INCLUDE` 设为包含 QtCore、QtGui、QtWidgets 的绝对路径。

```sh
cd wps-office
./verify.sh
./install.py
```

- 验证脚本用临时 HOME 测试编译、入口生成、重复执行及回退。它不启动图形界面。
- 安装器生成 `~/.local/lib/wps-xwayland/` 中的启动脚本、样式库和图标，将 `~/.local/bin/` 下的 wps、et、wpp、wpspdf 指向启动脚本。命令行使用时需将该目录放在 /usr/bin 前。
- 明确使用系统 WPS 命令的五个桌面入口会生成用户级覆盖。保留 %F、%U 和图标等原字段；已有桌面快捷方式也会检查。遇到不认识的自定义启动命令时停止。显式运行 `/usr/bin/wps` 会绕过该启动器。
- 已有配置发生改变时会打印备份目录。完整退出 WPS 和托盘进程后重新启动。普通样式更新无需注销。
- 用户名和安装位置会影响 SVG 路径，请在目标用户下重新编译。仓库不保存编译产物、开发包或厂商程序。

## 启动欢迎页

[启动页适配](splash/splash.cpp)由用户启动器加载。文字、表格、演示和 PDF 共用 `wpsoffice` 外壳。在 X11 或 XWayland 上，只有该外壳明确把首选窗口类型声明为 `_NET_WM_WINDOW_TYPE_SPLASH` 时，才在首次显示前设置 `override_redirect`，让欢迎页自行定位和绘制。普通窗口、文档窗口和对话框不改变。无需修改 WPS、Qt 或窗口管理器。

升级已有安装请执行 `python3 -B maintain.py --install`，下次完全退出并重开 WPS 时生效。临时停用可使用 `WPS_NATIVE_SPLASH=1 wps`，持续停用可创建 `~/.local/lib/wps-xwayland/splash.so.disabled`。这些操作不影响光标和选项主题。

## 缩放、指针与输入法

[launch](launch) 为四个入口选用 X11 的 xcb 后端，在 COSMIC 下走 XWayland。屏幕缩放为 200% 时实测 XWayland 只提供 96 DPI，因此给 WPS 设置 `QT_FONT_DPI=192` 和 `XCURSOR_SIZE=48`。沿用桌面的指针主题。数字针对这台机器固定，换缩放比例后应调整。Qt、GTK 和 XIM 均指向 Fcitx，输入引擎仍在 Fcitx5 中选择。验证时用 WowType 输入 nihao，按空格确认“你好”上屏。

### 让自绘光标跟随系统主题

[光标补丁](cursor/cursor.c) 与选项样式独立。启动器使用与主题相同的版本检查，通过 LD_PRELOAD 加载 cursor.so。仅处理已知 WPS 进程通过 XCB 创建的单色光标。普通箭头和原生文本光标继续走原来的路径。

当前版本在本机缩放下使用 64×64 单色位图。补丁按热点和掩码轮廓识别用途，从当前 Xcursor 主题读取最接近的指针，通过 XRender 创建支持透明度的光标，同时采用主题自带的热点。只在创建指针时处理，无需持续监听鼠标移动。替换图像不改变点击和选行行为。

| WPS 场景 | 优先选择 | 相近指针 |
| --- | --- | --- |
| 文字左侧选行、表格公式栏选区 | right_ptr | left_ptr、default |
| 带对齐标记的文字插入 | text | xterm、ibeam |
| 表格单元格选择 | cell | plus、crosshair |
| 列、行选择 | down-arrow、right-arrow | center_ptr、right_ptr 或 left_ptr |
| 调列宽、调行高 | col-resize、row-resize | ew-resize、ns-resize 等 |

没有可用的主题资源、未识别的特殊工具光标或版本不匹配时保留原行为。隐藏的排版提示小图案不会随替换后的文本指针显示。规则在 XWayland、200% 缩放、Bibata-Modern-Ice 48 像素下验证。更换 WPS 版本或缩放后可能需要重新采样。

完全退出 WPS 后用 `WPS_NATIVE_CURSOR=1 wps` 可暂时关闭光标替换。创建 `~/.local/lib/wps-xwayland/cursor.so.disabled` 可以持续禁用，移除标记后重新启动即可恢复。该开关不影响缩放、Fcitx 和选项主题。验证时在工具栏、左侧灰色区域、纸张和空白段落间移动指针，再检查表格的单元格、行号、列号和分隔线。

## 为什么窗口看起来不同

WPS 自带 Qt 5.12.12，使用 `kso_qt` 命名空间。安装目录下的 `skins/2019white/skin.ini` 分别为 [common] 和 [wpsoffice] 指定样式和不同的 RCC 资源。隔离环境里读取到的运行时状态如下。

| 进程 | 窗口类 | 原始样式 |
| --- | --- | --- |
| wpsoffice | QSplashScreen 等外壳控件 | KPromeStyle |
| wps | KxWpsMainWindow | KWPSStyle_2018 |
| wps、et、wpp | KxOptionsDlg | KWPSStyle_2018 |

两套样式都运行在 Qt 上。不同模块可以分别选择皮肤、控件和布局。保留旧编辑组件以降低迁移成本是可能的工程原因，厂商的实际决策尚未确认。WPS 主界面不是每一部分都用 KPromeStyle。

只改皮肤配置或只给对话框设置 KPromeStyle，测试截图没有变化。强制对子控件逐个替换样式会使部分下拉文字被截断，复选框也变成黑白。测试的系统 Kvantum 插件由 Qt 5.15 构建，WPS 自带的 Qt 加载器报告不兼容。本项目保留 WPS 原控件，以主工具栏的字号菜单为下拉框样式参考。文字、表格、演示分别使用蓝、绿、橙三种强调色，无需安装 Kvantum。

## 主题如何生效

1. 启动器核对 dpkg 中的 WPS 版本。匹配时通过 `LD_PRELOAD` 加载用户目录的 options.so。环境变量会被子进程继承，库加载范围大于实际应用样式的范围。WPS 升级后会跳过此库，请重新验证兼容性后再支持新版本。
2. [entry.cpp](theme/entry.cpp) 拦截 WPS 自带 Qt 的 `QDialog::exec()`。仅在 `/opt/kingsoft/wps-office/office6/` 下的 `wps`、`et`、`wpp` 打开 `KxOptionsDlg` 时，入口才会从同目录载入 `options-theme.so`。这份库使用编辑器自带的 Qt，未能载入时保留原对话框。
3. [style.cpp](theme/style.cpp) 检查浅色调色板，根据窗口字体行高计算标题栏、分组和按钮的间距。分组按有无标题和内部布局区分，扣除 Qt 已预留的空间后再设置内容边距。无标题分组省略标题栏和分隔线。
4. [options.inc](theme/options.inc) 是嵌入 C++ 的 Qt 样式表。按选择器设置导航、分组、按钮、输入框、下拉列表、复选框、单选框及滚动条。[arc-art](arc-art) 提供分隔线、勾、半选、圆点和箭头。要改颜色、间距或状态，编辑后重新运行安装器。

文字、表格和演示共用选项窗口类，分别使用 KxWpsOptionsListWidget、KxEtOptionsListWidget 和 KxWppOptionsListWidget 导航。三个组件的所有选项页共享这套浅色样式。只有该对话框及其子控件树内匹配规则的部分会跟随主题。控件自己的样式表和自绘代码可能覆盖部分效果，例如修订页的颜色选择器。字体、段落等其他对话框、PDF、深色面板和系统其他 Qt 应用未应用该主题。

手工验证时分别打开文字、表格、演示的“文件 → 选项”。

- 在“视图”检查标题上下留白、第一行与分隔线的距离、最后一行与底边的距离。切换页面时，底部按钮应与页面边框分开。
- 检查表格“常规与保存”里的无标题分组，再展开“编辑”里的方向下拉框。短选项应完整可读，箭头应随菜单开合翻转。
- 在“自定义功能区”和“快速访问工具栏”分别检查查找框。放大镜、输入区应共用一层圆角外框，悬停时边框加深，键盘焦点进入后整框显示强调色。输入 `pdf` 验证命令筛选，再检查滚动条、禁用态和 Tab 焦点。
- 在“备份设置”检查路径与浏览按钮的间距，在“安全性”检查密码输入框的间距。表格“重新计算”的最大误差应能完整显示 `0.001`，演示“常规与保存”的默认文件位置应能显示常用短路径。取消并再次打开，确认分组间距没有累加。

## 禁用和回退

完全退出 WPS 后使用 `WPS_NATIVE_OPTIONS=1 wps` 可临时跳过样式。长期禁用可执行下面第一行，恢复时执行第二行。两者均保留启动器中的缩放、指针和输入法设置。

```sh
touch ~/.local/lib/wps-xwayland/options.so.disabled
rm -f ~/.local/lib/wps-xwayland/options.so.disabled
```

要撤销一次安装，运行 `./install.py --restore <安装时打印的备份目录>`。回退只处理该次写入的文件，检测到后续修改会停止。多次安装请从最近一次开始依次回退。既有手动安装的备份没有 manifest.json，不能用该命令恢复。

窗口焦点描边和阴影由 COSMIC 与 WPS 处理，选项样式库只负责应用内部控件。

## WowType 候选窗缩放

WPS 启动器按 192 DPI 运行，Fcitx 5 的 X11 候选窗独立读取 DPI。
[独立候选窗插件](ime/candidates.cpp) 在 X11 报告不超过 96 DPI 时，对
`wps`、`et`、`wpp`、`wpspdf`、`wpsoffice` 使用 2 倍绘制，并换算悬停和点击坐标。
这是针对当前 200% 桌面的固定倍率。仅接管 WPS 内置 Fcitx 4 前端中的 WowType，使用浅色圆角外观，支持键盘选词、点击和滚轮翻页。其他应用、原生 Wayland、其他输入法、非 Classic UI 和较高的 Xft DPI 继续使用原有绘制路径。

[Fcitx 5.1.19 的默认配置](https://github.com/fcitx/fcitx5/blob/5.1.19/CMakeLists.txt#L45)对 WPS 关闭了行内预编辑。强制打开时，文字正文和表格单元格收到了拼音却没有绘制，候选窗也不再显示拼音。因此保留正文的默认行为。在[查找和替换的输入框](docs/wowtype-find.png)中切到 WowType，按一次 `Ctrl+Alt+P` 可切换为行内拼音，再按一次恢复。实测关闭查找框后，正文仍按原设置显示拼音。

检查候选窗圆角时，请截取 [COSMIC 合成后的画面](docs/wowtype-cosmic.png)。直接在没有合成器的 Xvfb 中截图，透明的四角可能显示为黑色。测试时可在白色文档上输入 `wo`，检查候选窗四角是否自然透出底色和阴影，再分别验证退格、Esc 取消和空格上屏。

**已有本项目启动器**时，在 [DAM 后端](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam/backend) 目录运行 `./install.sh` 即可接入 DAM。维护页的「WPS 输入法候选窗」监听软件包、插件和构建脚本的变化，并每 6 小时补查。DAM 在临时目录获取匹配的 Fcitx、XCB 开发包，只编译用户插件，不再下载或修改 Fcitx 源码。

- `dam logs fcitx-wps` 查看日志，`dam run fcitx-wps` 手动重试。
- `dam disable fcitx-wps` 暂停自动维护，`dam enable fcitx-wps` 恢复。暂停保留已构建模块。
- 模块安装在 `~/.local/lib/wps-fcitx5/candidates/<版本>/`。入口仅在版本、插件和描述文件校验都通过时加载模块，其他情况使用系统组件。构建完成后不打断输入，下次启动 Fcitx 5 或重新登录时生效。

**首次安装**需要已有用户自启动项 `org.fcitx.Fcitx5.desktop`。在 Debian/Ubuntu amd64 上准备 C++20 编译器、pkg-config、binutils 及 Fcitx5Core、Pango、Cairo、XCB Xinerama 开发文件，在 `wps-office` 目录运行以下命令。

```bash
./ime/install.sh
# 可选，接入 DAM
(cd ../../cosmic-extensions/cosmic-dam/backend && ./install.sh)
```

首次安装会备份自启动项，调整用户自启动和 D-Bus 激活入口，仅为 Fcitx 进程设置插件搜索路径。DAM 将可选模块和维护单元名登记在 `~/.local/lib/wps-fcitx5/integration.conf`。运行 `./ime/install.sh --remove` 并重新登录可卸载启动器并暂停已登记的任务。没有该文件时可单独使用 WPS 插件。

在装好 WowType、Xvfb、xauth、xwininfo、libXtst、python3-dbus 和 python3-gi 的环境下，执行 `bash ime/tests/nested.sh` 可用临时用户目录、独立显示与 D-Bus 测试选词、切换焦点及普通应用回退。

### 升级后维护选项主题与光标

已有安装运行 `python3 -B maintain.py --install`，首次安装先执行 `install.py`。维护器只更新本项目的启动器、构建脚本及四个动态库，保留原缩放、输入法和三个独立停用标记。其他桌面的定时任务也可执行以下两条命令。

```sh
python3 -B ~/.local/lib/wps-xwayland/maintenance/maintain.py
python3 -B ~/.local/lib/wps-xwayland/maintenance/maintain.py --valid
```

软件包、WPS 私有 Qt 库或构建输入变化时以 -O2 重建。缺少 Qt 头文件时从已配置的 APT 源下载 qtbase5-dev 到用户缓存，无需安装系统包。校验导出符号、动态库及预加载，发布前复查版本。校验不通过时启动器跳过主题、光标和启动页模块，仍保留原缩放与中文输入设置。重新启动 WPS 后生效。接口验证不能保证新版对话框布局和自绘光标形状不变。独立安装且未接入维护器时，沿用原来的版本限制。
