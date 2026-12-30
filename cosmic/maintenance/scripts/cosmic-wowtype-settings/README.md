# Fcitx 5 顶栏输入法图标

| 状态 | 图标 | SVG 源文件 |
| --- | --- | --- |
| WowType 中文 | 中 | [zh.svg](tray/zh.svg) |
| WowType 英文 | A | [en.svg](tray/en.svg) |
| 美式键盘 | US | [us.svg](tray/us.svg) |

三个图标共用 24 × 24 画布和圆角外框。修改字形只需编辑对应的 SVG，保留 `currentColor`。面板使用固定浅色或深色时以面板为准，其余情况跟随 COSMIC 明暗模式。

[托盘模块补丁](tray.patch)按输入法 ID 和 WowType 子模式选择图标。Fcitx 通过 librsvg 直接读取 `~/.local/share/fcitx5/dam-tray/` 下的 SVG，向 Status Hub 提供 16、22、32、48 像素的图标。缺失、解析失败或遇到其他模式时使用原有标识。请保留 Fcitx 的「优先使用文字图标」，该选项让托盘使用子模式标签来选择图案。

## 更新本机已有安装

本机使用 [WPS 候选窗启动器](../../../../wps-office/ime/fcitx5-wps)提供的用户插件目录，保留原有的 `libclassicui.so`。需要 Ubuntu 的 `fcitx5-modules 5.1.19-1`、同版本源码和开发头文件、C++20、patch、pkg-config 和 librsvg2-dev。将 `SRC` 设为解包的 Fcitx 5 源码目录，从此目录执行。

```bash
set -e
base="$HOME/.local/lib/cosmic-wowtype-settings"
plugins="$HOME/.local/lib/wps-fcitx5"
test -x "$plugins/fcitx5-wps"
test -r "$plugins/libclassicui.so"
./build-tray "$SRC" "$plugins/libnotificationitem.so"
install -Dm644 -t "$base/tray" tray/*.svg
install -m755 maintain "$base/maintain"
install -m644 ../../systemd/cosmic-wowtype-settings.path "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user try-restart cosmic-wowtype-settings.path
"$base/maintain"
```

首次加载或更换模块时，完成当前输入后重启 Fcitx 5 或重新登录。只修改 SVG 时，重新复制 `tray/*.svg` 并执行 `dam run wowtype` 即可。现有启动器在系统模块版本变化后会回退到发行版插件，升级后需核对版本并重新适配。DAM 维护颜色和资源，不自动编译托盘模块。

回退时将用户插件目录中的 `libnotificationitem.so` 移出并重启 Fcitx 5。保留 `libclassicui.so` 和启动器即可继续使用 WPS 候选窗缩放。
