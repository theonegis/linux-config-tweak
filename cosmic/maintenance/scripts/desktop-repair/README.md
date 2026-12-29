# 桌面修复的自动维护

四个用户级任务分别维护 Warp 的动态直角、微信字体和输入法、COSMIC 通知弹窗与通知历史。标识依次为 warp、wechat、notifications、history。

每个任务监听 dpkg 状态与关联文件，登录后约 1 分钟检查一次，之后每 6 小时重试。它们不会主动关闭终端、退出微信、重载面板或清空通知历史。应用重新打开后使用新配置，COSMIC 组件在下次登录时使用新构建。

构建目录位于 ~/.cache，使用 APT 已配置的源码索引获取与安装包匹配的源码。编译需要本机的 C 编译器、Wayland 开发文件、HarfBuzz、Rust stable 和可用的磁盘空间。只编译当前版本对应的补丁。若上游修改了接口或源码暂时不可用，请查看相应日志。校验失败时不发布新构建，系统程序变化时本地启动脚本会暂时调用官方版本。微信保留最近一次验证的私有字体。

手动检查全部任务

```sh
systemctl --user start desktop-repair@{warp,wechat,notifications,history}.service
systemctl --user list-timers 'desktop-repair*'
journalctl --user -u 'desktop-repair@*.service' -n 50 --no-pager
```

暂停自动维护，不卸载已有修复

```sh
systemctl --user disable --now desktop-repair@{warp,wechat,notifications,history}.{path,timer}
```

原始启动项与微信配置在 backup 目录。releases 按组件和版本存放已验证的文件。通知历史通过 ~/.local/bin/cosmic-applet-notifications 启动。Warp 的四角补色沿用原来 Solarized Dark 的边框色。微信专用配置和两个应用的启动命令以维护目录里的模板为准，修改时请同步模板。

## 微信行内拼音

在 COSMIC 下，微信 4.1.13.29 使用 Wayland 的 text-input-v3 时，输入未确认的拼音后切换焦点，可能出现候选窗消失、带下划线的拼音留在原输入框且退格无效的情况。用户级 [微信启动项](wechat.desktop) 保留 Wayland 窗口，改由 Qt 的 Fcitx 模块直接处理预编辑和失焦清理。更新后从托盘退出微信，再从应用列表启动。

微信的 Qt 候选窗可能不显示 SVG 高亮和翻页图标。[WowType 维护程序](../cosmic-wowtype-settings/maintain) 优先使用已安装的同主题 PNG，缺少时沿用对应的 SVG。浅色和深色主题均保留圆角背景与高亮底色。

可在未登录微信的网络设置中用空白输入框复测，不用保存设置。切换到 WowType，输入 `wo`，按两次退格应依次显示 `w` 和空白。再次输入 `wo`，切到另一栏后返回，检查是否残留带下划线的拼音。最后输入 `wo` 并按空格，确认可以用退格删除“我”。
