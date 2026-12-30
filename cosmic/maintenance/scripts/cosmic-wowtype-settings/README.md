# Fcitx 5 顶栏输入法图标

| 状态 | 图标 | SVG 源文件 |
| --- | --- | --- |
| WowType 中文 | 中 | [zh.svg](tray/zh.svg) |
| WowType 英文 | A | [en.svg](tray/en.svg) |
| 美式键盘 | US | [us.svg](tray/us.svg) |

三个图标共用 24 × 24 画布和圆角外框。修改字形只需编辑对应的 SVG，保留 `currentColor`。面板使用固定浅色或深色时以面板为准，其余情况跟随 COSMIC 明暗模式。

[托盘模块补丁](tray.patch)按输入法 ID 和 WowType 子模式选择图标。Fcitx 通过 librsvg 直接读取 `~/.local/share/fcitx5/dam-tray/` 下的 SVG，向 Status Hub 提供 16、22、32、48 像素的图标。缺失、解析失败或遇到其他模式时使用原有标识。请保留 Fcitx 的「优先使用文字图标」，该选项让托盘使用子模式标签来选择图案。

## 升级后自动重建

在已有本机 WowType 维护脚本和 [Fcitx 启动器](../../../../wps-office/ime/fcitx5-wps) 的环境中，从仓库的 `cosmic` 目录运行 `./install.sh`。安装程序只迁移已识别的启动器，首次接入时启用 `fcitx-tray` 任务，保留其他输入法配置和已有暂停状态。

- DAM 统一监听 dpkg。Fcitx 5、模块或相关运行库变化后触发检查，登录后和每 6 小时补查。补丁、构建脚本及图标渲染头文件的已安装副本也受监听。
- 需要启用匹配的 APT 源码源和二进制源，具备 C++20、binutils、dpkg-dev、patch、pkg-config 以及 Cairo 和 GLib 开发环境。DAM 临时解包匹配的 Fcitx 及 librsvg 开发包，不执行系统安装。只缓存一份上游源码压缩包。
- 构建使用 `-O2 -DNDEBUG`。确认软件包版本、补丁、模块入口和动态链接后，将模块发布到 `~/.local/lib/cosmic-wowtype-settings/modules/<版本>/`。每次启动由启动器核对版本和 SHA-256。若新版本缺少源码、补丁无法应用或校验失败，保留系统模块可用，后续巡检重试。上游接口有改动时可能需要调整补丁。
- 为避免丢失正在输入的内容，构建完成后不强制重启 Fcitx。下次登录时加载。WPS 候选窗的 `libclassicui.so` 由 [DAM 的 fcitx-wps 任务](../../../../wps-office/README.md#wowtype-候选窗缩放) 独立构建和校验。

## 查看与恢复

用 `dam tasks` 查看开关，`dam patches` 查看下次启动状态，`dam logs fcitx-tray` 排查问题，`dam run fcitx-tray` 重试。暂停自动维护用 `dam disable fcitx-tray`。如需回退到原生图标，暂停后将对应版本的 `libnotificationitem.so` 移出并重新登录。恢复时执行 `dam enable fcitx-tray` 和 `dam run fcitx-tray`。

修改 SVG 无需重新编译。从本目录执行以下命令即可更新已有安装。

```bash
install -Dm644 -t "$HOME/.local/lib/cosmic-wowtype-settings/tray" tray/*.svg
dam run wowtype
```
