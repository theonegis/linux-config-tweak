# Umbriel 桌面配置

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
