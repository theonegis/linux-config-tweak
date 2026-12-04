# Umbriel 桌面配置

## 触控板手势

本机的 Umbriel `a5acdbc91027` 可通过 `LD_PRELOAD` 加载[手势扩展](gestures/preload.c)。三指拖动由 libinput 生成。Stacking 和 scrolling 使用相同的四指方向。

- **四指垂直滑动**沿用 Umbriel 原生的工作区切换动画。
- **四指水平滑动**在松手时聚焦左侧或右侧的窗口，每次切换一个窗口。Stacking 按窗口位置顺序循环，scrolling 会把聚焦窗口带入视野。

以上方向使用 Umbriel 默认的纵向工作区排列。三指拖动需要触控板驱动支持。

构建需要 C 编译器、`pkg-config` 及 `wlroots-0.20`、`wayland-server` 和 `libinput` 1.27 或更新版本的开发文件。在仓库根目录执行：

```bash
umbriel/gestures/install.sh --test
umbriel/gestures/install.sh
```

安装把启动脚本和共享库放到 `~/.local/libexec/umbriel-gestures/`，并为 `umbriel.service` 添加用户级 drop-in。下次登录 Umbriel 时生效。可用 `journalctl --user -b -u umbriel.service -g umbriel-gestures` 查看载入与三指拖动状态。Umbriel 版本变化后，启动脚本会自动回到该版本的默认手势。

如需恢复默认，移除 `~/.config/systemd/user/umbriel.service.d/40-touchpad-gestures.conf`，运行 `systemctl --user daemon-reload`，再重新登录 Umbriel。

## 输入法与文件管理器

在运行 Umbriel、Noctalia 5.4 或更新版和 Fcitx5 的图形会话里执行：

```bash
bash umbriel/install-input-and-files.sh
```

需要安装 WowType、Luciole（含 FileChooser 门户）、XDG Desktop Portal，以及系统 Python 的 `dbus` 模块（Fedora 的 `python3-dbus`）。脚本为当前 Fcitx5 输入组设置美式键盘和 WowType。控制其他输入组时请分别设置。WowType 的「单按 Shift 切换中英文」应开启，这是 WowType 的默认值。

- **美** 为美式键盘，**中**和**英**分别为 WowType 的中文、英文模式。用 `Ctrl+Space` 切换键盘和 WowType，用单按 `Shift` 切换 WowType 中英文。
- 顶栏组件只读取 Fcitx5 和 WowType 的 D-Bus 状态。Noctalia 的键盘布局 OSD 单独关闭，Fcitx5 的切换提示保留。WowType 候选栏和模式提示由 WowType 管理。如果托盘抽屉已启用且只固定了 Fcitx5 图标，脚本会将它移回抽屉，顶栏使用新字标。
- 目录默认关联和 `org.freedesktop.FileManager1` 使用 Luciole。Umbriel 会话的 XDG FileChooser 优先使用 Luciole，GTK 作为后备。应用自带的文件对话框是否经过 XDG FileChooser 由应用决定。
- 若使用自定义 Umbriel 配置，将本目录 `config.toml` 的 `Mod+E` 绑定合入现有文件，按下时从主目录打开 Luciole。

## 窗口最大化

窗口最大化按钮、`Super+M`和`Super+Ctrl+F`使用 Umbriel 的普通最大化，遵循布局间距和面板预留区域。Noctalia 顶栏在窗口最大化和还原时使用同一套边距、内边距、圆角和阴影设置。

## 窗口位置交换

`Ctrl+Shift+方向键`将当前窗口与对应方向的相邻窗口交换位置。堆叠布局通过[交换脚本](swap-window.py)处理浮动窗口，平铺布局使用 Umbriel 的方向交换。部署这些绑定时，将脚本复制到`~/.config/umbriel/swap-window.py`。

## 最小化与恢复动画

[补丁](minimize-animation/minimize-animation.patch)基于 Umbriel `a5acdbc91027`。最小化沿用关闭窗口的淡出动画，`[animation.windows_out]`将两者设为 360 毫秒。从最小化恢复时，窗口在原位置和原尺寸上淡入 240 毫秒。

在当前用户下运行`sh umbriel/minimize-animation/install.sh`即可下载固定版本、验证源码、编译并安装到`~/.local/libexec/umbriel-minimize/`。构建需要该版本 Umbriel 的开发依赖、Meson、Ninja 和 C++23 编译器。服务配置在下次登录 Umbriel 时生效，并会加载已有的手势扩展。系统 Umbriel 版本变化后，启动器会自动回到系统版本。手动回退时移除`~/.config/systemd/user/umbriel.service.d/50-minimize-animation.conf`，执行`systemctl --user daemon-reload`并重新登录。
