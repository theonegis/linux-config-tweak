# Bennu 的 .hidden 维护

Desktop Appearance Manager 只重建 Bennu 主程序。系统安装的搜索服务、解码器、隔离工具和文件选择器继续使用原版。补丁基于 [Bennu v0.6.2](https://github.com/nsjsv/Bennu/tree/v0.6.2)，源码提交为 `63cc328384e78451ff8452ad0846aa40298bafe3`。涉及上游代码的 [dot-hidden.patch](dot-hidden.patch) 沿用 [GPL-3.0-or-later](https://github.com/nsjsv/Bennu/blob/v0.6.2/LICENSE)。

## 隐藏名单

在要隐藏条目的目录中创建普通文件 `.hidden`。每行写一个完整名称，区分大小写，保留前后空格，支持中文和 CRLF 换行。例如隐藏主目录下的两个文件夹，可以在 `~/.hidden` 写入以下内容。

```text
Public
Templates
```

Ctrl+H 切换显示。名单只影响这一层目录的浏览，不影响读取权限或搜索索引。符号链接、不可读文件和大于 1 MiB 的名单会被忽略。

## 何时使用官方版

首次检查、Bennu 更新或系统程序被替换后，DAM 会在下载源码前直接测试 `/usr/bin/bennu`。测试在独立的 Xvfb、COSMIC 和 D-Bus 会话中运行，使用临时主目录和独立剪贴板。它通过全选并复制得到当前列表的文件路径，不读取用户文件或桌面剪贴板。

1. 验证名单中的文件、文件夹及中文名称被隐藏，名称相似的其他条目正常显示。
2. 按 Ctrl+H 验证所有条目可见，再按一次检查是否恢复。
3. 在窗口保持打开时替换名单，验证先前的条目重新出现，新指定的条目隐藏。

只有全部通过才会暂停补丁，跳过源码下载和编译，下次启动直接执行系统版。不会删除已有补丁，也不会关闭正在使用的窗口。版本和程序文件未变时复用明确的检测结果。新版若失去支持，自动恢复补丁构建。检测无法确认时继续原有的补丁维护流程，下一次巡检会重试。可以用 `dam patches` 查看下次启动的选择。

测试需要 COSMIC、Xvfb、xauth、xwininfo、libXtst、dbus-run-session 和 wl-clipboard。本机可复用 `~/.local/lib/cosmic-auto-build/probe-tools` 中的 Xvfb。每次检测限时 40 秒。

## 维护方式

- 用户级 `dam-packages.path` 等待 dpkg 安静后按包名分发。Bennu 更新会触发 `cosmic-local-build@bennu.service`，登录后和每六小时补查。任务和其他构建共用 DAM 编译锁。已匹配的版本只做本机校验。
- 从完整 Debian 版本推导正式版标签，例如 `0.6.2-1` 对应 `v0.6.2`。只拉取对应标签，检查 Git 提交和 Cargo 工作区版本。补丁无法直接应用时，会取回补丁基准提交并尝试 Git 三方合并。发生冲突就停止。使用上游的 Cargo.lock，先运行四项 .hidden 测试，再编译 app-ui 并核对程序版本。发布前重新检查包版本和补丁，使用同一文件系统内的原子替换。
- 需要 Git、Rust stable、Cargo、pkg-config、dpkg-dev 和 Bennu 常规构建依赖。当前 Pop!_OS 上缺少的 ALSA、ACL、attr、dav1d 开发包按系统运行库版本临时解包。编译不使用 sudo。缓存位于 `~/.cache/desktop-appearance-manager/bennu/target`，停止构建后可以清理。
- `~/.local/bin/bennu` 和用户 D-Bus 激活入口复用同一个启动器，保留原有参数。版本、补丁或程序文件与 `~/.local/lib/bennu-hidden/ready.json` 不符时，启动器使用 `/usr/bin/bennu`。没有正式标签、网络不可用、代码冲突或测试失败时不会发布未验证程序。后续巡检会重试，源码不兼容时需要人工更新补丁。
- 运行中的 Bennu 不会被重启，完全退出后再启动即可使用新构建。直接调用 `/usr/bin/bennu` 始终运行系统版。

## 常用命令

```sh
dam tasks
dam run bennu
dam logs bennu
dam patches
dam report
```

`dam disable bennu` 暂停自动检查，`dam enable bennu` 恢复检查。要暂时使用原版，创建 `~/.local/lib/bennu-hidden/disabled` 空文件。删除这个标记即可恢复补丁。两种方式都不改动用户的隐藏名单。

## 复现编译

安装 DAM 后可在其安装目录运行以下命令，使用与自动任务相同的源码、配方和测试。若当前安装已经匹配，任务会跳过编译。

```sh
cd ~/.local/lib/desktop-appearance-manager
/usr/bin/python3 -B -m dam.bennu
```
