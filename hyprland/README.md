# Hyprland 与 Dux 的堆叠式桌面

这份配置来自 CachyOS 上实际使用的桌面。普通窗口默认浮动，可以重叠、拖动、贴边、最大化和最小化。Dux Shell 提供顶栏、Dock、Spotlight、工作区总览和截图入口。基准版本是 Hyprland 0.57.2、Dux Shell 2.1.2、Quickshell 0.3.2、Qt 6.12.1、Fcitx5 5.1.24 和 WowType 0.7.14。

## 常用操作

这里的 `Mod` 是 `Super` 键。

| 操作 | 行为 |
| --- | --- |
| 四指上滑 | 打开窗口总览，点击可切换或恢复已最小化的窗口 |
| 四指下滑 | 关闭缩略图，并逐一最小化窗口以显示桌面 |
| 四指横滑 | 切换工作区 |
| 三指拖动 | 由触控板处理拖动 |
| `Alt+Tab`、`Alt+Shift+Tab` | 显示 74 个逻辑像素的应用图标，包含已最小化的窗口。松开 Alt 即切换到选中的窗口，最小化的窗口会恢复 |
| `Mod+Tab`、`Mod+Shift+Tab` | 打开三维窗口预览，按住 Mod 正向或反向选窗，松开 Mod 激活，Esc 取消 |
| `Mod+A`、`Mod+Space` | 分别打开 Dux 工作区总览和 Spotlight |
| `Mod+/` | 查看当前自定义快捷键 |
| `Mod+O` 或 `Mod+Alt+C` | 居中当前浮窗 |
| `Mod+H`、`Mod+M` | 分别最小化窗口、切换最大化 |
| `Mod+D` | 最小化应用窗口以显示桌面，再按一次恢复这一批窗口 |
| `Ctrl+Alt+方向键` | 在当前屏幕移动焦点浮窗，每次 48 个逻辑像素，支持长按 |
| `Mod+Alt+方向键` | 将焦点窗口移到相邻屏幕，鼠标同时移到目标屏幕中央 |
| `Mod+Ctrl+方向键` | 将鼠标单独移到相邻屏幕中央 |
| `Mod+方向键` | 将焦点窗口贴靠到当前屏幕的左、右、上或下半区 |
| `Mod+Shift+方向键` | 切换工作区，左、上切到上一个，右、下切到下一个 |
| `Mod+W`、`Mod+Q` | 分别关闭当前窗口、关闭同一应用类的窗口 |
| `Mod+Ctrl+F` 或 `Mod+Shift+T` | 切换当前窗口的浮动状态 |
| `Mod+Alt+F`、`Mod+Alt+S` | 将当前工作区切换到浮动、scrolling |
| `Mod+E`、`Mod+Enter`、`Mod+K` | 分别打开 Dux Files、Warp、Kitty |
| `Mod+S` 或 `Print` | 交互式选择截图区域 |
| `Mod+Shift+S` | 截取当前显示器 |
| `Mod+Ctrl+S` | 截取当前活动窗口 |

`Mod+/` 打开两套桌面共用的 [快捷键面板](data/linux-config-tweak/show-desktop-shortcuts.py)，显示 Hyprland 当前注册且带描述的自定义键。面板需要系统 Python 的 PyGObject、GTK 4 和 libadwaita 1.8 或更新版本。

## 实现细节

### 默认浮动、窗口边界和位置记忆

- [`hyprland.lua`](config/hypr/hyprland.lua) 通过全局窗口规则使新窗口默认浮动，保留 Dwindle 供手动平铺。点击窗体时聚焦并将点击交给应用，指针跨屏时保留键盘焦点，关闭窗口后回到最近使用的窗口。启用可抓取窗口边缘和8个逻辑像素的贴边间距。
- [`window-placement.lua`](config/hypr/window-placement.lua) 用 `Mod+Alt+F` 将当前工作区的普通窗口浮动，用 `Mod+Alt+S` 将它们放进原生 scrolling 布局。此后新打开的普通窗口跟随该工作区的模式。对话框、固定窗口和最大化或全屏窗口保留当前状态。
- 新窗口各自独立。拖到已有分组的标签栏上可手动加入，拖过窗体可以正常重叠。`Mod+R`、`Mod+[`和`Mod+]`仅在焦点位于普通平铺窗口时调整分割。`Mod+Shift+S`用于截取当前显示器，显示桌面和最小化分别用`Mod+D`和`Mod+H`。
- [`window-placement.lua`](config/hypr/window-placement.lua) 仅记忆应用主浮窗的尺寸与显示器相对坐标，按 `initial_class` 存入本机 `window-geometry.tsv`。关闭主窗口或退出会话时保存，重开时恢复。打开窗口时等插件完成 `app-popup` 分类再恢复几何，对话框留用应用提供的尺寸和位置，关闭时也不会写入同一应用的主窗口记录。它保留旧存档格式的读取，并在显示器布局或顶栏、Dock 的保留区域变化时重新约束窗口边界。该状态文件由会话生成。
- 鼠标可以把已有浮窗拖过屏幕边缘，松手后保留拖动位置。键盘同屏移动沿用上述可用区域，窗口移动到顶栏、Dock 或屏幕边缘时停止。跨屏键根据显示器的位置、缩放和旋转选择对应方向的最近输出。窗口跨屏从焦点窗口所在屏幕出发，鼠标单独跨屏从指针所在屏幕出发。目标方向没有可用屏幕时不移动。原来的方向式窗口移动还可用 `Mod+Shift+H/J/K/L`，按工作区移动窗口可用 `Mod+Ctrl+U/I`。
- [原生窗口控件插件](config/hypr/plugins/native-window-controls.cpp) 针对 Hyprland 0.57.2 补齐原生 Wayland 最小化事件和 `xdg_toplevel` 最大化状态同步，让应用自己的按钮继续工作。插件还会为有内嵌几何的客户端同步表面的裁切和点击坐标，并在浮窗超过工作区时按边框占用尺寸约束浮窗。
- 插件根据 Wayland 父窗口或模态标记，以及 XWayland 的弹窗关系和窗口类型识别独立弹窗。独立弹窗跳过主窗几何记忆，并关闭合成器描边、阴影和背景模糊。`app-popup` 使用应用提供的完整表面，`app-popup-framed` 使用经验证的可见内容框。内容框为不透明矩形且输入区完整覆盖时，额外标记 `app-popup-opaque`，由合成器应用 12 个逻辑像素的圆角。应用自绘的圆角和透明边缘保留原有轮廓。
- Hylki 欢迎弹窗的 Wayland 表面比内容框四边各多 20 个逻辑像素。Hyprland 原先将表面限制在内容框内，截断了右上角关闭按钮。插件按 `xdg_surface` 声明的内容原点放置完整表面，保留应用绘制的边缘与阴影，并用同一个偏移校正点击位置。
- SCX Manager 的 Wayland 主窗虽然声明为模态，但没有父窗口，因此继续应用主窗口的裁剪、圆角和焦点边框。它的子对话框仍按弹窗处理。
- Synology Drive Client 的 XWayland 主窗声明为对话框，实际父窗口是未映射的 Qt 客户端管理窗口。插件按主窗的 `cloud-drive-ui` 类、初始标题及父窗口映射状态加例外，恢复主窗口的圆角、焦点边框和几何记忆。
- FlClash 的 Flutter 内容绘制在 Wayland 子表面上。浮动时，GTK 把子表面放在 `xdg_surface` 的内嵌坐标处。Hyprland 0.57.2 又从窗口内容原点应用了这个偏移，在上边和左边露出黑底并裁掉对边。插件 1.4 在计算纹理位置和裁切范围之前，只对 `com.follow.clash` 中恰好处于该偏移的非弹窗子表面归零偏移，保留原生 Wayland 与最大化状态。
- WPS 在 XWayland 下绘制自己的标题栏，拖动时会发送 `_NET_WM_MOVERESIZE`。Hyprland 0.57.2 已公布该协议，但没有处理其窗口移动请求。插件 1.6 将 WPS 左键发出的移动请求交给 Hyprland 的拖动控制器。最大化时 WPS 可能只发出按下时的移动请求，也可能不发送该请求。插件以标题栏中段的左键按下和后续移动为准。移动达到 8 个逻辑像素时还原浮窗尺寸，并将原标题栏抓取点对准指针，再开始原生拖动。松开左键时先结束拖动，WPS 随后收到对应的释放事件。
- WPS 浮动主窗在 192 DPI 下会自行绘制一圈 10 个源像素的灰边。插件 1.11 同步向内裁剪主表面及焦点描边。合成器阴影仍用原外框计算，因此 [Lua 规则](config/hypr/window-controls.lua) 关闭 WPS 浮窗在原边界上的阴影，消除焦点描边外的透明带。最大化和对话框继续沿用各自的规则。
- [`desktop-shortcuts.lua`](config/hypr/desktop-shortcuts.lua) 为 ChatGPT 自绘标题栏补上双击最大化和还原。处理范围限定在中段，避开菜单和控件，保留应用处理点击的机会。最大化时阻止标题栏启动 Wayland 拖动。[`chatgpt.desktop`](data/applications/chatgpt.desktop) 让启动器使用原生 Wayland。

### 暖白与松绿外观

- 普通窗口使用松绿焦点描边 `#316B53` 与灰绿非焦点描边 `#8D978A`。主窗以 16 个逻辑像素的圆角为基准，圆角曲率为 `3.2`，非焦点窗口变暗幅度为 `8%`。窗口样式在 Dux 生成的布局及颜色设置后应用。[`hyprland.lua`](config/hypr/hyprland.lua)
- 窗口打开时从所在显示器的顶部滑入并淡入，关闭时从当前位置向屏幕底边滑动并线性淡出，各用时150毫秒。最大化与还原在原窗口和目标区域之间缩放，用时120毫秒。[`hyprland.lua`](config/hypr/hyprland.lua)
- 单独最小化采用200毫秒的 Genie 效果。GLSL让窗口快照靠近 Dock 的一侧先收窄，再收进当前显示器上对应的应用图标。图标位置不可用时，快照收向当前屏幕底部中央。实际窗口立即隐藏，可从 Dock 恢复。插件未加载时直接最小化。批量显示桌面采用即时切换。[`window-actions.lua`](config/hypr/window-actions.lua) · [`native-window-controls.cpp`](config/hypr/plugins/native-window-controls.cpp)
- Dock 只在主屏 `eDP-1` 底部显示，使用任务栏模式，横跨主屏宽度，图标居中。图标尺寸为 40 像素，间距为 12 像素，背景不透明度为 90%。Dock 图层以背景模糊呈现磨砂效果，悬停图标按余弦曲线放大到 `112%`。全新安装采用仓库的 Dock 样式。已有 Dock 可在 Dux 的 Dock 外观设置里填入这些数值，沿用自己的固定项目和顺序。[`settings.json`](config/dms/settings.json)
- 四指上滑和 `Alt+Tab` 共用参考 Liquid Glass 材质的面板。暖白半透明渐变、内沿高光和背景模糊构成玻璃效果，选中的项目带松绿细描边。面板外的松绿遮罩不透明度约为 `20%`，Hyprland 图层规则用 `ignore_alpha = 0.70` 将模糊限定在面板内。四指上滑打开的窗口总览上浮 12 个逻辑像素并淡入，`Alt+Tab` 即时显示图标，图标面板和图标按 1.2 倍布局，图标网格的外边距为 10 个逻辑像素。[`window-thumbnails.qml`](config/hypr/window-thumbnails.qml) · [Hyprland 图层规则](https://wiki.hypr.land/0.57.0/configuring/core/rules/layer-rules/) · [Apple 材质设计指南](https://developer.apple.com/design/human-interface-guidelines/materials)

### GTK 浮动对话框顶部看起来被裁掉

插件在 Wayland 独立浮动对话框提交表面时比较内容框、表面四边、输入区和不透明内容。只有四边输入区与 GTK 的对称调整尺寸区域一致，且不透明内容覆盖中部并与上下边吻合时，才用内容框做裁剪并启用 `app-popup-framed`。XWayland、Hylki、微信以及没有足够几何证据的对话框继续使用完整表面。

隔离会话用 GTK 3 和 GTK 4 的标题栏、消息框、文件选择器及 libadwaita 测试窗口核对内容与按钮。升级检查会复查 GTK 对话框的圆角和零描边。

**原因。** Hyprland 0.57.2 为 Wayland `xdg_toplevel` 初始化左、右、上、下四条平铺边，其中也包括堆叠布局里的独立浮动对话框。GTK 收到这些状态后，按四边贴合的窗口绘制，自行省去部分边缘装饰。消息框的上沿因此会显得被切平，带标题栏的对话框也会失去正常的顶部轮廓。即使合成器已经关闭弹窗圆角，GTK 仍会根据收到的平铺状态绘制。[Hyprland 0.57.2 的状态初始化源码](https://github.com/hyprwm/Hyprland/blob/v0.57.2/src/protocols/XDGShell.cpp#L164-L169)

**修复策略。** 窗口处于浮动状态且未最大化或全屏时，插件清除发给原生 Wayland 对话框的四条平铺边，用原先的尺寸发送新的 `configure` 事件。弹窗类型或窗口状态变化时重新计算，窗口退出适用范围时恢复 Hyprland 的平铺边标记。GTK 或 libadwaita 可继续绘制自己的标题栏和圆角。

**插件机制与版本。** Hyprland 官方提供 C++ 插件接口和 `hyprctl plugin load` 加载命令。仓库自行维护 `native-window-controls` 的实现，编译后的 `.so` 在 Hyprland 进程内运行。插件以 Hyprland 0.57.2 为基准，加载时检查 ABI。升级后的编译和验证由[升级检查](#原生窗口插件升级检查)触发。[Hyprland 官方插件文档](https://wiki.hypr.land/hyprland-plugins/using-plugins/)

| 实现文件 | 职责 |
| --- | --- |
| [`config/hypr/plugins/native-window-controls.cpp`](config/hypr/plugins/native-window-controls.cpp) | `isAppPopup` 识别对话框，`syncWaylandWindowState` 判定窗口状态，`reportWaylandWindowState` 更新平铺边并重新发送配置 |
| [`config/hypr/window-controls.lua`](config/hypr/window-controls.lua) | 登录时启动兼容性检查，把弹窗外观规则应用到 `app-popup` |
| [`config/hypr/plugins/check-native-window-controls.py`](config/hypr/plugins/check-native-window-controls.py) | 核对会话和头文件版本，编译插件，在隔离会话验证后加载 |
| [`install.py`](install.py) | 部署源码、检查脚本及 Lua 配置 |

此前 GenOffice 的保存确认框还有一处 GTK 3 样式调整。该调整针对空标题栏的上角和底色，由 GTK 3 主题模块加载。[`data/gtk-3.0/modules/desktop-theme.c`](data/gtk-3.0/modules/desktop-theme.c)

**验证。** 用 `hyprctl plugin list` 确认加载了 `native-window-controls` 1.21。可用 `hyprctl -j clients` 查看弹窗标签，再以地址查询 `hyprctl getprop 'address:<窗口地址>' rounding`。带有 `app-popup-opaque` 的弹窗应为 `12`，其余由应用绘制边缘的弹窗应为 `0`。两类的 `border_size` 都应为 `0`。

XWayland 窗口提供有效的 `_GTK_FRAME_EXTENTS` 时，插件会按四边声明的边距，将系统描边画到内容边缘。ONLYOFFICE 的浮动主窗口还会按同一边距裁去外圈，并让窗口内容与描边共用 Hyprland 的圆角。窗口规则关闭该浮窗外圈原有的阴影和模糊。插件响应边距属性的更新，窗口大小和输入区域仍由客户端管理。WPS 使用它自己的裁切规则。

同一工作区的多个浮动窗口可以各自保持最大化，切换窗口时会显示当前聚焦的窗口。浮窗最大化沿用平铺的外边距，焦点描边和圆角按普通窗口规则绘制。Dux 顶栏在最大化时保留原有的间距和形状。恢复已有 Dux 配置时，将各顶栏的 `maximizeDetection` 设为 `false`。真正全屏仍由 Hyprland 按原有方式处理。

### Qt 5 与 Qt 6 原生 Wayland 对话框

插件按 Wayland 客户端进程核对同一代 Qt Widgets、Qt Wayland Client 库并缓存结果，用于识别完整覆盖表面的 Qt 对话框。合成器圆角遵循相同的内容框、不透明区域和输入区检查，并适用于满足条件的其他原生 Wayland 和 XWayland 对话框。[原生窗口控件插件](config/hypr/plugins/native-window-controls.cpp)

装有对应 Qt Widgets 和 Wayland Client 开发文件时，升级检查会构建 Qt 5 和 Qt 6 测试窗口，复查圆角、无描边和按钮点击。XWayland 测试比较实心矩形及应用自绘透明角的截图，核对四角像素。[Qt 测试窗口](config/hypr/plugins/qt-wayland-dialog-probe.cpp) · [升级检查脚本](config/hypr/plugins/check-native-window-controls.py)

### 应用总览、最小化和切换

- [`window-thumbnails.qml`](config/hypr/window-thumbnails.qml) 使用 Quickshell 的 Hyprland 窗口列表和 Wayland `ScreencopyView`，按焦点历史排列已映射的窗口。四指上滑的窗口总览以及 `Alt+Tab` 图标切换都包含最小化窗口。选中最小化窗口后，按窗口地址恢复并聚焦原窗口。`Alt+Tab` 图标模式暂停窗口捕获。缩略图获取不到内容时显示应用图标。标题居中，英文使用 Inter，简体中文通过 [Fontconfig 回退配置](config/hypr/window-thumbnails-fonts.conf) 使用 Sarasa UI SC。
- [`open-apps.sh`](config/hypr/open-apps.sh) 在会话启动时预热缩略图服务，并通过 IPC 打开或关闭总览。缩略图进程设置 `QS_DISABLE_DMABUF=1`，这套桌面用共享内存捕获。图标切换和三维切换的按键及确认事件由 Hyprland 直接传给 Quickshell。一次切换期间保持窗口列表顺序，松开对应的修饰键后激活选中的窗口。
- [`WindowStack.qml`](config/hypr/WindowStack.qml) 为 `Mod+Tab` 显示沿斜向排开的透视窗口。卡片左边较高，窗口越远，尺寸越小，间距也越紧。卡片使用窗口快照，连续按 Tab 时沿原方向平滑移动并循环回到队尾。叠放布局参考 [CKFlip3D 的 Cascade 演示](https://github.com/CYMERKAROL/CKFlip3D#showcase)。
- [`window-actions.lua`](config/hypr/window-actions.lua) 为 `Mod+D` 记录本次最小化的窗口及其工作区。再次按键恢复这一批窗口，并回到原焦点。已经最小化的窗口可以继续通过 Dock 恢复。
- [`window-actions.lua`](config/hypr/window-actions.lua) 给每个最小化窗口分配独立的特殊工作区。Dux 的当前工作区过滤会保留这些窗口，应用全部最小化时在 Dock 图标下显示一个小圆点，图标保持原亮度。点击 Dock 图标按窗口地址恢复原窗口，点击 ChatGPT 托盘图标也会请求 Hyprland 恢复。普通浮窗在聚焦前提升，最大化窗口获得焦点时会把同一工作区里其他未固定的浮窗移到后方。
- Warp 曾出现顶栏显示已聚焦、ChatGPT 窗口却仍盖在前面的现象。浮窗的焦点与叠放顺序是两份状态，给最大化窗口焦点还可能留下普通浮窗压在它上面。窗口缩略图、`Mod+Tab` 和 Dock 最终都使用上述置前逻辑。

### Dux 顶栏、Dock、截图和输入法

- [Dux 设置](config/dms/settings.json) 保存顶栏布局、绿色主题、模糊、Dock 的居中任务栏样式和图标大小。开启 `restoreSpecialWorkspaceOnClick`，配合最小化逻辑。[`session.json`](state/dms/session.json) 保存用于恢复的 Dock 固定项目与浅色模式。Dux 生成的颜色、显示器、输入和快捷键模块在 [`config/hypr/dms/`](config/hypr/dms/)。
- 输入法默认在系统托盘与剪贴板之间占用一个独立胶囊，可在 Dux 顶栏设置里调整位置或停用。胶囊以 Sarasa UI SC 显示「美／中／英」，沿用系统图标的主题前景色和 Fcitx 原有的点击与菜单行为。停用胶囊后，Fcitx 由托盘按现有可见性设置显示。[托盘与输入法图标组件](data/dms/tray-uniform/TrayItemIcon.normalized.qml)
- [输入状态监听器](data/dms/tray-uniform/wowtype-mode.py) 每 200 毫秒查询 Fcitx5 D-Bus 的当前输入法和 WowType 自己的模式，只在状态变更时给 QML 发 JSON。短暂没有聚焦的文本框时保留最后已知输入法。「美」代表美式键盘，「中」和「英」代表 WowType 中文和英文模式。使用其他输入法或 WowType 翻译模式时，胶囊显示系统键盘图标。
- [托盘启动覆盖](config/systemd/user/dms.service.d/60-tray-uniform.conf) 让 [`prepare.py`](data/dms/tray-uniform/prepare.py) 解出已安装版本的内置 UI，并将原始、定制和新版托盘文件三方合并。合并失败，或定制界面启动后 30 秒内异常退出时，会使用 Dux 内置 UI。运行超过 30 秒后异常退出时，服务重启会继续使用定制界面，避免输入法字标、Settings 和垃圾桶图标一起恢复成默认外观。
- 同一个启动覆盖为 Dux Settings 和垃圾桶使用 Colloid 图标，并给新加入 Dock 的白色或浅灰色圆角底板加细浅灰边。SVG 和栅格图都先渲染到 128 × 128 再判断，已带边线的图标会跳过。切换 Dux 二进制版本后会重新生成覆盖。若新版改变相关 QML，各组单独跳过并在服务日志记录原因。当前覆盖已在 Dux 2.1.2 验证。
- Dux 使用 Colloid 系列主题时，Dock 和应用启动器列表、网格共用[图标量测模块](data/dms/tray-uniform/modules/TrayArtwork/app-artwork.h)。优先使用主题中的同名或对应功能的图标。保留原图时，规则外框按可见尺寸等比例缩放，不规则图形放在宽度约为槽位 `87.5%` 的白色圆角底板上。图标安装脚本为 PdfCraft、WordCraft 和 Yazi 安装对应功能的 Colloid 图标，为 R 使用主题里的同名图标，并将 Strata 原图按比例缩小。
- 可选的 [日历托盘隐藏配置](config/systemd/user/dms.service.d/61-hide-calendar-tray.conf) 给 `dms.service` 设置 `DMS_HIDE_TRAYIDS=dank-calendar`，由 Dux 托盘组件过滤。
- [高 DPI 截图补丁](patches/dux-shell-2.1.2-screenshot-hidpi.patch) 以输出缩放倍率生成截图工具条和指针提示，使用 Pango/Cairo 渲染浮层文字。只给区域截图调用单独编译的 `screenshot-hidpi`，找不到时回退到 `dms screenshot region`。窗口和全屏截图直接用 Dux 自带命令。[Dux 源码许可证](patches/dux-shell-LICENSE)。
- [Fcitx5 配置](config/fcitx5/) 将 WowType 设为默认输入法，保留美式键盘。候选栏使用仓库的 [微信输入法 SVG 主题](../fcitx5-theme)，浅色为 `wechat-light`，深色为 `wechat-dark`。当前机器使用 [WowType 用户服务](config/systemd/user/wowtype-fcitx5.service) 和本地 [运行包装器](data/wowtype-runtime/run)。
- 登录后，Fcitx5 在 Wayland 环境就绪时启动，注册 D-Bus 名称并预加载 WowType，图形会话、Dux 和依赖该会话的自启动应用随后继续。[Wayland 启动顺序](config/systemd/user/wowtype-fcitx5.service.d/10-wayland-ready.conf)

### 输入法切换提示

[Dux 设置](config/dms/settings.json) 的 `osdInputMethodEnabled=false` 关闭切换输入法时屏幕下方居中的名称提示。Dux 根据托盘的输入法变化决定是否显示该屏幕提示。顶栏字标仍由输入状态监听器更新，输入光标旁的提示和候选栏仍由 Fcitx5、WowType 管理。

可以运行 `dms ipc call settings set osdInputMethodEnabled false` 在当前会话即时应用，再用 `dms ipc call settings get osdInputMethodEnabled` 确认。按 Ctrl+Space 在美式键盘和 WowType 之间切换时，可用 `hyprctl -j layers` 检查 Dux 是否新增了 `dms:osd` 显示层。

### 登录、文件管理和应用外观

- [`greetd/config.toml`](system/etc/greetd/config.toml) 将 Dux Greeter 设为默认登录界面，启动 Hyprland，并使用 `/var/cache/dms-greeter` 保存缓存。[登录界面 Lua 配置](system/etc/greetd/dms-hypr.lua) 让独立的 `greeter` 账户使用系统安装的 `Bibata-Modern-Ice` XCursor 主题，大小为 24。当前 `display-manager.service` 对应 `greetd.service`。仓库也保留 [greetd 会话列表](system/etc/greetd/environments) 与 [Hyprland 的 NVIDIA 条件环境脚本](system/etc/profile.d/Hyprland.sh)。
- 输完密码后，greeter 退出并把显示器交给用户的 Hyprland 会话。[启动壁纸](config/hypr/startup-wallpaper.qml) 随用户会话启动，显示 Dux 上次保存的纯壁纸图像。Dux 就绪后会关闭过渡图层。每个屏幕单独保存图像，首次运行或新连接的屏幕在 Dux 绘制壁纸后生成缓存。Dux 定制界面也缓存在 `${XDG_CACHE_HOME:-$HOME/.cache}/dms-tray-uniform/`，跨登录复用，安装的 Dux 或定制组件变化时重新生成。只在生成界面缓存时离屏运行 Dux 的检测，启动失败标记保留在当前运行时目录。

### CachyOS 开机菜单与登录界面

这台机器的两次登录前卡住都发生在 Plymouth 退出超时之后，`greetd` 一直在等 `plymouth-quit-wait.service`。使用 `sdboot-manage` 管理 systemd-boot 启动项的机器可采用 [Plymouth 配置](system/etc/sdboot-manage.conf.d/90-disable-plymouth.conf)。先备份 `/boot/loader/entries`，并核对本机 `LINUX_OPTIONS` 和 `LINUX_FALLBACK_OPTIONS` 中需要保留的参数。本配置关闭开机动画，保留原机常用的 `nowatchdog quiet`。

从仓库根目录执行：

```bash
sudo install -Dm644 hyprland/system/etc/sdboot-manage.conf.d/90-disable-plymouth.conf /etc/sdboot-manage.conf.d/90-disable-plymouth.conf
sudo sdboot-manage gen && sudo bootctl list
sudo bootctl set-timeout 2
```

在 `bootctl list` 中核对各内核启动项的 `options` 含有 `plymouth.enable=0`。最后一条命令将内核选择菜单的持久等待时间设为 2 秒。
- 标准会话由 Hyprland 启动钩子同步 D-Bus 激活环境并启动 `hyprland-session.target`。使用 UWSM 会话时，[UWSM 环境](config/uwsm/env) 提供相应的 Qt、GTK、Electron 和光标配置。
- Dux Files 的设备侧栏依赖 `udisks2`，网络位置依赖 `gvfs`。CachyOS 可用 `sudo pacman -S --needed udisks2 gvfs` 补齐。D-Bus 按需启动两项服务。可用 `dfiles ipc devices.list --json` 和 `dfiles ipc network.mounts --json` 确认两项都返回 `available: true`。

### Strata 文件管理器与文件选择器

在 Hyprland 会话中执行以下命令，将 Strata 设为目录默认应用，让它处理打开文件所在位置，并注册 XDG FileChooser 后端。使用门户的应用随后会打开 Strata 的文件选择器。

```bash
xdg-mime default io.github.lgse.Strata.desktop inode/directory
install -Dm644 /usr/share/dbus-1/services/io.github.lgse.Strata.FileManager1.service \
  "${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services/io.github.lgse.Strata.FileManager1.service"
strata --install-portal
```

上面的服务文件路径适用于 CachyOS 的 `strata-bin` 软件包。`strata --install-portal` 会为当前桌面写入文件选择器优先级并重启门户前端。使用应用内置对话框的软件由应用自身决定如何选择文件。[Strata FileChooser 文档](https://github.com/lgse/strata/blob/v1.2.2/docs/portal-file-chooser.md)
- GTK 的窗口控件顺序可用 `gsettings set org.gnome.desktop.wm.preferences button-layout ':minimize,maximize,close'` 恢复。GTK 2 保留 ZorinGreen-Light，GTK 3 的 `settings.ini` 按本机会话使用 ZorinBlue-Light。UWSM 下加载 [GTK 3 主题模块](data/gtk-3.0/modules/desktop-theme.c) 时，沿用模块的 ZorinGreen-Light 默认样式及 Firefox、LibreOffice 等应用的例外。图标主题依赖 Colloid-Catppuccin 和派生主题 Colloid-Catppuccin-Uniform。
- Firefox 的 Hyprland 规则去掉合成器外框。启用 GTK 3 主题模块时，Firefox 进程使用 Adwaita 并清除 GTK 装饰边距和阴影。浏览器界面使用 Firefox 自带的浅色主题。
- GenOffice 的 Electron 保存确认框使用 GTK 3 绘制。对话框下缘有圆角，顶部空标题栏仍用不同的底色和直角样式。[主题模块](data/gtk-3.0/modules/desktop-theme.c) 只在 GenOffice 进程中将空标题栏的上角和底色对齐到 ZorinGreen-Light 的对话框正文。更新模块后完全退出并重开 GenOffice。
- ONLYOFFICE 的[启动入口](data/onlyoffice/run)会加载 GTK 3 主题模块，为消息框的正文和按钮栏增加内边距。XWayland 舍入后的尺寸容不下换行文字时，模块会按实测宽度调整消息框的最小尺寸。安装器沿用软件包的桌面入口及文档操作。
- `xwayland.force_zero_scaling` 让 XWayland 客户端以原生像素渲染。WowType 的[启动前步骤](config/systemd/user/wowtype-fcitx5.service.d/20-xwayland-dpi.conf) 运行 [`set-xwayland-dpi`](data/wowtype-runtime/set-xwayland-dpi)，按内屏或首个活动输出的缩放倍率计算 `96 × scale`，将结果写到 XWayland 的 `Xft.dpi`，保留其它 X 资源。它为 WPS 候选框和 Synology Drive 提供 DPI。本机 2 倍缩放时为 192。
- Dux 和 UWSM 使用 Bibata-Modern-Ice，尺寸为 24。`set-xwayland-dpi` 也用会话的 `XCURSOR_THEME` 和 `XCURSOR_SIZE` 设置 XWayland 的默认指针，使继承该指针的 ONLYOFFICE 保存确认框与编辑区的指针尺寸一致。

- 普通 GTK 4 应用通过主题名使用 ZorinBlue-Light。现有会话主题名为 `Adwaita` 时，[用户级主题映射](data/themes/Adwaita) 也会将 `Adwaita/gtk-4.0` 指向 `ZorinBlue-Light/gtk-4.0`。libadwaita 由自己的样式管理器载入外观，继续读取系统浅色／深色偏好。[libadwaita 样式实现](https://github.com/GNOME/libadwaita/blob/1.10.0/src/adw-style-manager.c#L411-L436)。

### GTK 与 Qt 界面主题、字体和应用入口

- GTK 3、GTK 4 和 libadwaita 使用会话的 `org.gnome.desktop.interface font-name`。GTK 3 和 GTK 4 的 `settings.ini` 都记录 `Inter Medium 11`，供未提供会话设置的环境使用。
- Dux 的界面字体默认使用 Medium（500）。
- [`qt5ct`](config/qt5ct/qt5ct.conf) 和 [`qt6ct`](config/qt6ct/qt6ct.conf) 将通用界面字体设为 `Inter Medium 11`。[`hyprland.lua`](config/hypr/hyprland.lua) 与 [UWSM 环境](config/uwsm/env) 设置 `QT_QPA_PLATFORMTHEME=qt6ct:qt5ct`，让 Qt 5 和 Qt 6 各自找到对应插件。[Fontconfig 回退](config/fontconfig/conf.d/52-qt-ui-fallback.conf) 用 Sarasa UI SC 补齐 Inter 缺少的中文字符，ChatGPT 另有 [CJK 回退配置](config/fontconfig/conf.d/53-chatgpt-cjk.conf)。
- [默认字重规则](config/fontconfig/conf.d/60-ui-default-weight.conf) 为 Inter、苹方等桌面默认字体的 Regular 请求优先选择 Medium，适用于通过 Fontconfig 读取这些字体的浏览器和 Electron 应用。应用内嵌的字体由应用渲染，缺少 Medium 的字体按可用字重匹配。完全退出并重开应用后加载规则。
- Firefox 使用[浏览器界面样式](data/firefox/medium-ui.css)将标签、地址栏和菜单面板的默认字重设为 500。恢复配置时，将样式放入 `about:support` 所示配置档案的 `chrome/` 目录，在 `chrome/userChrome.css` 顶部加入 `@import "medium-ui.css";`，并在 `about:config` 启用 `toolkit.legacyUserProfileCustomizations.stylesheets` 后重启 Firefox。
- Qt 5 和 Qt 6 的 Qt Widgets 应用通过 `qt5ct`、`qt6ct` 的 `style=kvantum` 读取默认样式，并共用 [Kvantum 的 KvMojaveMixed 主题](config/Kvantum/kvantum.kvconfig)。应用自行指定的样式继续生效，例如腾讯会议启动器为自带的 Qt 运行时选择 Fusion。
- [Print Settings 的桌面入口](data/applications/system-config-printer.desktop) 启用 `ZorinBlue-Light`，并通过 `FONTCONFIG_FILE` 为该进程加载[专用字体配置](config/fontconfig/system-config-printer.conf)。它包含系统 Fontconfig 配置，并在应用请求 GTK 的默认 Adwaita Sans 时优先匹配 Inter 和 Sarasa UI SC。

### 网页默认字体

Chrome 的网页默认正文字体按字形选择。拉丁文字优先使用 Inter Medium，回退到 Helvetica。简体中文优先使用苹方 Medium，回退到 Sarasa UI SC。缺失的符号字形回退到 Noto Sans Symbols，彩色表情使用 Noto Color Emoji。网站指定的字体及 `@font-face` 继续按网页样式加载。[Fontconfig 浏览器回退设置](config/fontconfig/conf.d/55-browser-web-fallback.conf)

- Chrome 的普通和无衬线字体由配置档案的 `Preferences` 控制。完全退出浏览器后，将 `webkit.webprefs.fonts` 下的 `standard` 和 `sansserif` 两组中的 `Zyyy`、`Hans` 都设为 `,Inter,Helvetica`。开头的逗号表示按顺序选择可用字体。
- [Keyboard Layout](data/applications/kbd-layout-viewer5.desktop) 和 [Fcitx 5 Migration Wizard](data/applications/org.fcitx.fcitx5-migrator.desktop) 的用户级桌面入口设置 `NoDisplay=true`，让应用菜单和 Dux Spotlight 省略这两个项目。原有命令仍可直接调用。

### 腾讯会议原生 Wayland 和高 DPI 缩放

CachyOS 上的 `wemeet-bin` 3.26.10.401-5 自带 Qt Wayland 插件，但包里的 `/usr/bin/wemeet` 会在 Wayland 会话中选择 `xcb`。本机启用了 `xwayland.force_zero_scaling`，原启动方式下使用的窗口记忆尺寸为 188 × 334 逻辑像素。

[腾讯会议启动器](data/wemeet-wayland/run) 在 Wayland 会话中设定 `QT_QPA_PLATFORM=wayland`，加载应用自带的插件，并沿用原启动脚本的库路径、Fusion 样式和 Bubblewrap 隔离设置。`QT_AUTO_SCREEN_SCALE_FACTOR=1` 让 Qt 读取输出缩放。在本机 2 倍缩放的内屏上，Hyprland 报告原生窗口的登录界面为 377 × 669 逻辑像素。X11 会话沿用包自带的启动脚本。

[桌面入口](data/applications/wemeetapp.desktop) 沿用发行版的应用 ID 和 `wemeet://` 关联，应用菜单与会议链接共享同一启动器。

### 微信中文输入、主窗口尺寸和 QQ 原生 Wayland

- [微信启动器](data/wechat-wayland/run) 为微信设定 `QT_QPA_PLATFORM=wayland` 和 `QT_IM_MODULE=text-input-unstable-v3`。微信通过 Hyprland 提供的 Wayland 输入协议连接当前 Fcitx5 会话。[桌面入口](data/applications/wechat.desktop) 启动微信时会在 Hyprland 上检查是否已有窗口。微信缩到托盘时，无参数的菜单启动通过 Dux 唤醒已有主窗。带参数的调用继续交给微信。
- 微信、QQ 和腾讯会议的登录窗与主窗共用应用 ID。[`window-placement.lua`](config/hypr/window-placement.lua) 用应用 ID 和已知逻辑尺寸识别登录窗及启动小窗，跳过这些窗口的位置与尺寸保存和恢复，并忽略旧记录中已知的小窗尺寸。应用登录后即使复用原窗口，也会在显示主窗时恢复已有的主窗记录。
- [QQ 启动参数](config/qq-flags.conf) 由 `linuxqq` 脚本读取。`--ozone-platform=wayland` 选择原生 Wayland，`--disable-features=Vulkan` 解决当前 QQ 的 Electron Wayland 后端与 Vulkan 的启动冲突。

- 微信启动器使用[专用 Fontconfig 配置](config/fontconfig/wechat.conf)，将输入框和聊天正文的默认字体统一为 Inter Medium 和苹方 Medium，表情使用 Noto Color Emoji。该配置为 Qt 5 的表情字体补齐中英文回退，并排除会抢占输入框英文字形的 Segoe UI Emoji。完全退出微信并从应用菜单重开后生效。
### WPS 中文输入和候选框缩放

WPS Office、Writer、Spreadsheets、Presentation 和 PDF 的[桌面入口](data/applications/) 给 XWayland 进程指定 `QT_IM_MODULE=fcitx` 和 `XMODIFIERS=@im=fcitx`，使用 WPS 自带的 Qt 输入法插件。入口内的 `QT_FONT_DPI=192` 对应本机的 2 倍缩放，候选框由 Fcitx5 按上面的 XWayland DPI 绘制。不同缩放倍率下可调整入口中的 DPI，并核对 WPS 自绘边缘的裁剪宽度。

## 在另一台机器恢复

### 一键安装

先安装 Python 3.11 以上、Hyprland 0.57.2 或更新的 Lua 版本、带用户服务的 Dux Shell、Quickshell 和常用桌面依赖。完整安装还需要 C/C++ 编译器、`pkg-config`、Qt 6 QML/Quick 和 GTK 3 开发文件。原生窗口插件需要[兼容性检查的依赖](#原生窗口插件升级检查)。安装 Colloid-Catppuccin 后，脚本会生成配套的 Dock 图标。

克隆完整仓库后，以目标桌面的普通用户运行。建议先退出图形桌面，在 TTY 运行。

```bash
./hyprland/install.py --dry-run
./hyprland/install.py
```

- 脚本遵循 XDG 配置、数据和状态目录。它先准备配置和编译插件，再将即将替换的现有文件备份到 `${XDG_STATE_HOME:-$HOME/.local/state}/hyprland-stacking/backups/` 下的时间戳目录。每份备份的 `manifest.json` 列出原路径、备份相对路径和本次新建的文件。
- 已有 `hypr/dms/outputs.lua` 原样保留。独立的静态 `hl.monitor({...})` 调用和常见旧版 `monitor = ...` 行可以迁移到该模块。脚本遇到无法确定的动态规则或自定义布局时会停止。请先把活动的显示器规则集中在 `hypr/dms/outputs.lua`，再运行脚本。
- 已有的 Dux 显示器配置、顶栏和 Dock 的屏幕分配及当前会话状态保留。新账户会获得仓库的默认顶栏、Dock 和自动匹配的显示器规则。
- 脚本会将 Dux 加入 Hyprland 会话的用户服务。`--config-only` 跳过安装时的 Qt 6 和 GTK 3 模块编译，仍安装登录时运行的原生窗口插件检查。发行版包、greetd、Firefox 配置档案及下文的应用专用设置按需配置。
- 安装器在发现 WowType 用户运行时后安装 Fcitx5 自启动入口、用户服务及启动顺序和 XWayland DPI 配置，并在图形会话目标中启用该服务。自启动入口也指向同一个 systemd 服务。WPS 覆盖入口只安装已存在对应发行版入口的应用组件。完整安装会构建 GenOffice 使用的 GTK 3 主题模块，由 UWSM 环境加载。

完成后重新登录 Hyprland。若用户的 systemd 实例仍在运行，例如启用了 linger，在登录前运行 `systemctl --user daemon-reload` 以载入新的 Dux 服务覆盖。

### 一键回滚

退出图形桌面后，在仓库根目录用安装时的普通用户运行。自定义 XDG 目录时，沿用安装时的路径。

```bash
./hyprland/install.py --rollback --dry-run
./hyprland/install.py --rollback
```

脚本读取最近一次安装的清单，恢复原文件并清理该次安装新增的文件。当前的 Hyprland 输出规则、Dux 显示器配置和顶栏／Dock 屏幕分配会保留。回到旧版 `hyprland.conf` 时，Hyprland 使用其原有显示器规则，安装后调整的 Lua 输出规则仍保存在 `hypr/dms/outputs.lua`。

回滚前，脚本会把即将变更的当前文件保存到该次备份的 `before-rollback-*` 子目录。如果原有配置是符号链接，脚本会恢复链接并在快照中保留回滚前的版本。重复运行仍指向同一次安装。回滚后重新登录 Hyprland。若 systemd 用户实例仍在运行，可在登录前执行 `systemctl --user daemon-reload`。

### 手动恢复

1. 先对照文件版本和本机现有配置。按需将 `config/`、`data/`、`state/` 里的选定文件放到 `${XDG_CONFIG_HOME:-$HOME/.config}`、`${XDG_DATA_HOME:-$HOME/.local/share}`、`${XDG_STATE_HOME:-$HOME/.local/state}` 的同名路径。已有 Dux 设置和固定项目时，可分别合并 `settings.json` 和 `session.json` 的键。Dux 可在修改主题和显示设置时重新生成部分 `hypr/dms/` 模块。
2. 安装 Hyprland、Dux Shell、Strata、Quickshell、XDG Desktop Portal Hyprland、Fontconfig、Inter 和 Sarasa UI SC。安装 Dux Files 后可通过 `Mod+E` 或 Dock 打开它。托盘扩展还需要 Git 和 Python 的 `dbus` 模块。保留字标和面板样式时，另外安装对应的桌面字体、Colloid 图标和 Bibata 光标。缺少派生图标主题时，可在 Dux 与 GTK/Qt 设置里选择已安装的 Colloid-Catppuccin。
3. 使用下面的命令构建需要的插件。确认 Hyprland 插件的头文件和运行中的版本、ABI 一致。Dux 托盘服务和 WowType 用户服务的启动命令使用默认的 `~/.local/share`。手动安装到自定义 `XDG_DATA_HOME` 时，同步调整服务和 QML 中的启动路径。
4. 按照 [WowType 安装说明](https://github.com/Gloridust/WowType) 准备匹配的 Fcitx5 和 WowType。在原机布局里，完整用户运行时放在 `~/.local/share/wowtype-runtime/usr/`，包含 Fcitx5、WowType 插件和词库。照这个布局恢复时启用仓库里的用户服务。使用发行版打包的 WowType 时，按发行版方式启动 Fcitx5 并保留输入法 profile 和主题配置。同一会话只启动一套 Fcitx5。
5. 将仓库的两个 `fcitx5-theme/wechat-*` 目录放到 `${XDG_DATA_HOME:-$HOME/.local/share}/fcitx5/themes/`。按 [Strata 文件管理器与文件选择器](#strata-文件管理器与文件选择器) 恢复目录关联和打开、保存对话框。
6. 登录配置是系统级别的。确认 `dms-greeter`、Hyprland、Quickshell 和 `greeter` 用户已存在。用软件包提供的 `sudo systemd-tmpfiles --create /usr/lib/tmpfiles.d/dms-greeter.conf` 创建缓存，确认 `/var/cache/dms-greeter` 归 `greeter` 所有且可写。将系统可读的 Bibata XCursor 主题安装到 `/usr/share/icons/Bibata-Modern-Ice`，将 [`dms-hypr.lua`](system/etc/greetd/dms-hypr.lua) 安装到 `/etc/greetd/dms-hypr.lua`。备份当前 `/etc/greetd/config.toml`，再将仓库中的 `[default_session]` 合入。启用 greetd 后，新设置在下次开机时生效。若还要移除 KDE 软件，先用 `pacman -R --print` 核对当前机器的依赖和删除清单，并备份当前 greetd 配置和会话文件。

### 恢复 Dock 图标和 Firefox 外观

从 `hyprland` 目录运行图标脚本，使用已安装的 Colloid-Catppuccin 生成派生主题中的 Dock 图标。自定义基底安装路径时传入 `--source-theme`。

```bash
python3 data/dms/tray-uniform/install-dock-icons.py
```

在 Dux 的浅色和深色图标设置中选择 `Colloid-Catppuccin-Uniform`。Dock 的 Applications 入口选自定义图标，使用脚本打印的九点 SVG 路径。合并 JSON 时将该路径填入 `dockConfigs[].launcherLogoCustomPath`，并将 `launcherLogoMode` 设为 `custom`。脚本会更新其生成的图标，保留派生主题中其余图标。

完全退出 Firefox，将下列设置合入 `about:profiles` 显示的当前 Firefox 配置目录中的 `user.js`，然后重新打开 Firefox。GTK 3 主题模块的构建和加载方式见下文。

```javascript
user_pref("extensions.activeThemeID", "firefox-compact-light@mozilla.org");
user_pref("widget.gtk.non-native-titlebar-buttons.enabled", true);
user_pref("widget.gtk.libadwaita-colors.enabled", false);
```

### 恢复 GTK 4 主题映射

安装包含 `ZorinBlue-Light/gtk-4.0` 的 Zorin 主题，CachyOS 上的软件包名为 `zorin-desktop-themes`。[`config/gtk-4.0/settings.ini`](config/gtk-4.0/settings.ini) 使用 `ZorinBlue-Light`。会话提供 GSettings 主题名时，可用 `gsettings set org.gnome.desktop.interface gtk-theme ZorinBlue-Light` 设为本机使用的值。避免全局设置 `GTK_THEME`，让 libadwaita 管理自己的外观。希望沿用会话主题名 `Adwaita` 时，可使用下方的 GTK 4 主题映射。

从 `hyprland` 目录执行以下命令。现有目标保留原样，首次安装使用仓库里的符号链接。

```bash
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
link="data/themes/Adwaita/gtk-4.0"
target="$data_home/themes/Adwaita/gtk-4.0"
if [ -r "$link/gtk.css" ]; then
  mkdir -p "$(dirname "$target")" && cp -anT -- "$link" "$target"
else
  printf '%s\n' '未找到 ZorinBlue-Light 的 GTK 4 样式，请先安装主题包。' >&2
fi
```

旧配置曾把 Zorin 样式和素材链接到 `~/.config/gtk-4.0/`。GTK 4 会把这里的 `gtk.css` 当作用户样式加载，连 libadwaita 应用也会受到影响。安装器会备份并移除这三个已知的 Zorin 链接。若通过 Dux 的「Apply GTK colors」手动添加了调色板，请从 GTK 4 用户样式中移除对应的 `dank-colors.css` 导入。关闭并重开应用以读取样式。音量控制应使用 Zorin 蓝色样式，GNOME 计算器应保留 libadwaita 外观。

### 恢复界面主题、字体和应用入口

安装 Inter、Sarasa UI SC、Fontconfig 和与系统 Qt 版本匹配的 `qt5ct`、`qt6ct`。Qt 也会搜索用户级 `qt5ct` 插件目录 `${XDG_DATA_HOME:-$HOME/.local/share}/qt5ct/plugins/platformthemes`。Print Settings 还需要 `system-config-printer` 和提供 `ZorinBlue-Light` GTK 3 样式的主题包。

在 CachyOS 上安装 `kvantum` 和 `kvantum-qt5`。前者提供 Qt 6 样式插件和 KvMojaveMixed 主题，后者提供 Qt 5 样式插件。安装器会复制两个 Qt 平台主题的配置和 `Kvantum/kvantum.kvconfig`。手动恢复时，将 `style=kvantum` 合入两个 `qt*ct.conf` 的 `[Appearance]`，并将 `theme=KvMojaveMixed` 合入 `Kvantum/kvantum.kvconfig` 的 `[General]`。重开应用后生效。

先合入 GTK、Qt、Hyprland 和 `config/fontconfig/conf.d/` 的配置，再从 `hyprland` 目录执行以下命令。已有同名桌面入口时，可只合入相关的 `Exec` 或 `NoDisplay` 字段。

```bash
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
gsettings set org.gnome.desktop.interface font-name 'Inter Medium 11'
install -Dm644 config/fontconfig/system-config-printer.conf \
  "$config_home/fontconfig/system-config-printer.conf"
install -d "$data_home/applications"
install -m 0644 data/applications/{system-config-printer,kbd-layout-viewer5,org.fcitx.fcitx5-migrator}.desktop \
  "$data_home/applications/"
```

新开 Hyprland 会话后，应用启动器和 D-Bus 激活环境会继承 Qt 的平台主题配置，重开应用即可加载字体。

### 恢复腾讯会议启动配置

以下命令从 `hyprland` 目录运行。安装与原机路径兼容的 `wemeet-bin`，并确认 `/usr/lib/wemeet/plugins/platforms/libqwayland-generic.so` 存在。使用 Bubblewrap 时沿用系统的 `bwrap`。

```bash
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
install -Dm755 data/wemeet-wayland/run "$data_home/wemeet-wayland/run"
install -Dm644 data/applications/wemeetapp.desktop "$data_home/applications/wemeetapp.desktop"
xdg-mime default wemeetapp.desktop x-scheme-handler/wemeet
```

关闭腾讯会议后，从菜单重开。合入 [窗口记忆配置](config/hypr/window-placement.lua) 后，旧记录中的已知登录窗尺寸会被自动忽略。

### 恢复微信与 QQ 启动配置

安装提供 `/opt/wechat/wechat` 的微信客户端、Fcitx5，以及支持读取 `qq-flags.conf` 的 `linuxqq`。微信托盘恢复需要当前的 Hyprland、Dux Shell 和 `jq`。先合入 `config/hypr/window-placement.lua`，然后从 `hyprland` 目录运行下列命令。已有 QQ 参数时，将仓库里的两项合入现有文件。

```bash
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
install -Dm755 data/wechat-wayland/run "$data_home/wechat-wayland/run"
install -Dm644 data/applications/wechat.desktop "$data_home/applications/wechat.desktop"
install -Dm644 config/qq-flags.conf "$config_home/qq-flags.conf"
hyprctl reload
```

install -Dm644 config/fontconfig/wechat.conf "$config_home/fontconfig/wechat.conf"
完整退出仍在托盘运行的微信或 QQ 后，从应用菜单重开，以便进程读取新的启动参数。如果旧的 `window-geometry.tsv` 已为微信存下异常尺寸，可在微信退出后备份该文件，删除 `wechat` 对应的一行，再重载 Hyprland，重新调整并保存主窗尺寸。

### 原生窗口插件升级检查

每次登录 Hyprland 时，Lua 会启动检查脚本。脚本比对当前会话和磁盘上 Hyprland 的版本、ABI 和可执行文件。系统更新后仍在运行旧会话时，重新登录即可在新会话检查。首次使用，或合成器构建、插件源码、窗口规则和测试代码变化时，脚本会用匹配的开发头文件重新编译，并在隔离的嵌套 Hyprland 中加载候选插件。

- **Wayland。** GTK 4 测试检查主窗口和浮动对话框的分类、圆角规则，以及客户端实际收到的平铺边状态。
- **Genie 最小化。** 嵌套会话检查窗口移入独立特殊工作区，用截图确认快照向 Dock 方向收窄，并验证从 Dock 和托盘恢复的是同一窗口。
- **WPS 和 XWayland。** 使用 [XWayland 测试窗口](config/hypr/plugins/wps-xwayland-probe.c) 复现 WPS 的 `wpsoffice` 窗口类别、10 像素自绘边框和发出或省略 `_NET_WM_MOVERESIZE` 的行为。检查器截取四边像素，确认焦点描边与窗体贴合。虚拟鼠标再验证达到拖动阈值后恢复原尺寸、保持标题栏抓取位置、跟随移动和在松开后停止。测试窗口无需安装 WPS。

编译以及 Wayland 和 XWayland 测试全部通过后才登记并加载构建产物。相同构建下次登录可复用通过验证的二进制，脚本会校验其摘要。失败时本次启动跳过插件加载，可查看 `${XDG_STATE_HOME:-$HOME/.local/state}/native-window-controls/last-check.log`。

依赖包括 Python 3.11 以上、提供 GTK 4 绑定的 PyGObject、`dbus-run-session`、`g++`、`cc`、`pkg-config`、匹配合成器构建的 Hyprland 和 Lua 开发头文件，以及 Xwayland、`grim`、XCB、OpenGL ES和 Wayland 客户端开发文件。

在 Hyprland 会话中手动重新编译并检查，保留当前会话中的插件状态。

```bash
python3 "${XDG_CONFIG_HOME:-$HOME/.config}/hypr/plugins/check-native-window-controls.py" --check-only --force
```

省略 `--check-only` 时，脚本会在当前会话尚未加载此插件的情况下加载通过验证的构建。实际 WPS 更新可能改变标题栏布局或自绘边框宽度，遇到这类变化可按 [WPS 实机验证](#wps-实机验证) 用临时文档复测。

### 构建本地模块

下面的命令从本目录运行。TrayArtwork 使用 Qt 6 的 `moc`、QtGui 私有头文件和 Wayland 客户端开发库。

```bash
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
build_dir=$(mktemp -d)

tray=data/dms/tray-uniform/modules/TrayArtwork
qt_moc=/usr/lib/qt6/moc
qt_qpa="$(pkg-config --variable=includedir Qt6Gui)/QtGui/$(pkg-config --modversion Qt6Gui)/QtGui"
"$qt_moc" $(pkg-config --cflags Qt6Qml Qt6Quick wayland-client) "$tray/alpha-bounds.cpp" \
  -o "$build_dir/alpha-bounds.moc"
g++ -std=c++17 -O2 -fPIC -shared -I"$build_dir" -I"$qt_qpa" "$tray/alpha-bounds.cpp" \
  $(pkg-config --cflags --libs Qt6Qml Qt6Quick wayland-client) -o "$build_dir/libtrayartwork.so"
install -Dm755 "$build_dir/libtrayartwork.so" \
  "$data_home/dms/tray-uniform/modules/TrayArtwork/libtrayartwork.so"

# 使用 UWSM 的 GTK 3 主题模块时才需要构建这一项。
cc -O2 -fPIC -shared data/gtk-3.0/modules/desktop-theme.c \
  $(pkg-config --cflags --libs gtk+-3.0 gmodule-2.0) -o "$build_dir/libdesktop-theme.so"
install -Dm755 "$build_dir/libdesktop-theme.so" \
  "$data_home/gtk-3.0/modules/libdesktop-theme.so"

systemctl --user daemon-reload
```

构建托盘扩展并安装好 Dux 服务覆盖文件后，可在 Hyprland 会话中用 `systemctl --user restart dms.service` 刷新 Shell。

### 构建区域截图助手

在 [Dux Shell v2.1.2](https://github.com/duxlabs-dev/dux-shell/tree/v2.1.2) 的源码根目录执行下面的命令。它需要 Go 1.27.3、C 编译器和提供 `pangocairo` 的开发库。将 `snapshot` 设置为本配置目录的绝对路径。

```bash
git apply --check "$snapshot/patches/dux-shell-2.1.2-screenshot-hidpi.patch"
git apply "$snapshot/patches/dux-shell-2.1.2-screenshot-hidpi.patch"
cd core
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
bin_dir=$(mktemp -d)
CGO_ENABLED=1 go build -trimpath -ldflags="-s -w" -o "$bin_dir/screenshot-hidpi" ./cmd/dms
install -Dm755 "$bin_dir/screenshot-hidpi" "$data_home/dms/screenshot-hidpi"
```

### 验证恢复结果

- `hyprctl configerrors` 应为空，`hyprctl plugin list` 应显示与版本匹配的 `native-window-controls`。
- 在普通浮窗上检查拖动、最小化、从 Dock 恢复。将 Warp 最大化并用 ChatGPT 浮窗覆盖，通过 `Alt+Tab`、`Mod+Tab` 和 Dock 分别切回 Warp，检查能输入且仍是最大化。
- 按住 `Ctrl+Alt+方向键` 检查浮窗是否停在当前屏幕可用区域内。连接第二台显示器后，分别试 `Mod+Alt+方向键` 和 `Mod+Ctrl+方向键`，确认窗口和鼠标一起跨屏、鼠标单独跨屏。
- 在 FlClash 的浮动、最大化和还原状态都检查标题栏四边，确认内容贴合窗口边框。
- 打开 SCX Manager，聚焦主窗时检查裁剪、圆角和焦点描边。其带父窗口的子对话框仍按弹窗规则显示。
- 在 Hylki 的欢迎弹窗确认右上角关闭按钮完整可见，点击后弹窗正常关闭。
- 按 [GTK 浮动对话框的验证步骤](#gtk-浮动对话框顶部看起来被裁掉) 检查顶部边缘、标题和按钮。
- 按 [WPS 实机验证](#wps-实机验证) 检查描边和标题栏拖动，再输入拼音并核对候选框缩放。打开 Synology Drive 检查主窗的边框和界面缩放。用 GenOffice 关闭一份有未保存修改的临时文档，检查确认框上下边缘，再选择取消。
- 从菜单打开腾讯会议，用 `hyprctl clients -j` 确认 `wemeetapp` 的 `xwayland` 为 `false`，登录窗口大小与当前输出的缩放匹配。用 `xdg-mime query default x-scheme-handler/wemeet` 确认会议链接由同一桌面入口处理。
- 在微信登录后的主窗中输入拼音并选择中文候选。调整主窗大小，关闭到托盘，再从应用菜单打开，核对窗口是否恢复到上次尺寸。
- 从菜单打开 QQ，用 `hyprctl clients -j` 确认 `QQ` 窗口的 `xwayland` 为 `false`。
- 最小化一个窗口，用 `Alt+Tab` 或 `Alt+Shift+Tab` 选中它，松开 Alt 后确认恢复原窗口。分别先松开 Tab 和先松开 Alt，确认都由 Alt 松开触发切换。所有窗口最小化时也能打开图标切换。检查四指上滑总览包含最小化窗口，四指下滑能到桌面。
- 分别试三种截图和输入状态，检查候选皮肤、托盘字标及窗口缩略图的中英文字体。
- 检查 Dock 的九点 Applications、Settings、Hylki、Warp 和垃圾桶。加入一个符合 Colloid 底板尺寸的白底图标，确认只出现一道细灰边。可用 `journalctl --user -u dms.service -b` 查看 Dux 更新后的覆盖结果。
- 用 `gsettings get org.gnome.desktop.interface font-name` 确认 GTK 会话字体为 `Inter Medium 11`。在 GTK 3、GTK 4、libadwaita、Qt 5 和 Qt 6 的界面中核对中英混排。Print Settings 的英文使用 Inter，中文字形回退到 Sarasa UI SC，并使用 Zorin 蓝色样式。
- 打开 Dux Spotlight，搜索 Keyboard Layout 和 Fcitx 5 Migration Wizard，确认两者都已隐藏。
- 用 `systemctl status display-manager.service` 核对 greetd，用 `xdg-mime query default inode/directory` 核对 Dux Files。

#### WPS 实机验证

测试环境为 Hyprland 0.57.2、`native-window-controls` 1.12、本机 WPS Writer（`wps-office-365` 12.1.2.29183-1）和 2 倍缩放的内屏。通过应用菜单的 WPS Writer 入口打开一份临时 `.docx`。聚焦文档窗口后，用 `hyprctl -j activewindow` 确认 `initialClass` 为 `wpsoffice`，且 `xwayland`、`floating` 都为 `true`。复测时可用同一命令记录窗口的 `at`、`size` 和 `fullscreen`。

| 验证项 | 操作 | 本机实测结果 |
| --- | --- | --- |
| 浮窗焦点描边 | 在空工作区截取桌面作为对照。打开并聚焦浮动主窗，截取窗口和周围区域，比较上、下、左、右四边的中点 | 四边均从桌面背景直接过渡到绿色描边和窗体。外侧与空桌面图的每通道差值不超过 4，未见灰色填充或透明带 |
| 最大化拖动还原 | 记录浮窗尺寸并最大化。按住标题栏中段的空白处，先轻移鼠标，再拖过 8 个逻辑像素的阈值，保持左键按下 | 轻移时仍为最大化。超过阈值后立即恢复到原来的 `1425 × 746` 逻辑像素，抓取点仍在标题栏内，距窗口上沿 26 个逻辑像素 |
| 跟随鼠标和松手停止 | 左键保持按下时，在可用区域内继续移动鼠标。记录窗口位置，松手，再单独移动鼠标 | 鼠标向右 43、向下 36 个逻辑像素时，窗口从 `[16, 123]` 移到 `[59, 159]`。松手前后和再次移动鼠标后，窗口位置都为 `[59, 159]` |
| 拖出屏幕边缘 | 再做一次拖动，使窗口左侧越过屏幕边缘，随后松手并移动鼠标 | 松手后窗口保留越界时的位置和尺寸。从仍可见的标题栏可将窗口拖回屏幕。[`window-placement.lua`](config/hypr/window-placement.lua) |

验证完成后关闭临时文档窗口并返回原工作区。

快照包含复现上述行为需要的配置和源码。窗口位置、剪贴板、通知、启动器搜索历史、词库与自定义词、缓存、系统登录备份、应用与编译产物留在本机。
