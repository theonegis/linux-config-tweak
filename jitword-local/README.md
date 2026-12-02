# JitWord 本地文档

JitWord 本地文档通过 systemd 用户服务在 `127.0.0.1:1234` 提供编辑器。应用菜单里的“JitWord 本地文档”会优先用 Chrome、Chromium 或 Edge 打开独立窗口。其他浏览器可以访问 [本机地址](http://127.0.0.1:1234/)。

## 安装

在使用应用的账户下运行，需有 Git、Python 3 和 systemd。

```bash
./jitword-local/install.sh
```

安装时下载固定版本的 JitWord SDK，也可以向脚本传入包含该提交的本地 Git 仓库。安装程序会启用 `jitword-local.service`，并立即启动服务。账户的 linger 关闭时，服务会在登录后自动启动。应用每次启动都使用本机打包的资源。

## 编辑和保存

- 用“打开”或拖放导入 DOCX、Markdown、HTML 和 JitWord JSON。“新建”默认保存为 DOCX。
- “保存”会在支持文件访问的浏览器中请求权限并写入选中的文件。第一次保存会打开另存为对话框，已关联的文件会写回原路径。浏览器缺少文件写入接口时，保存会下载文件。
- “导出”可以另存 DOCX、PDF、Markdown、HTML 和 JSON。复杂 DOCX 的字体、页眉页脚、分页、表格和图片应在写回原文件前用副本核对。
- 最近文档及自动草稿由当前浏览器配置文件保存。清除 `http://127.0.0.1:1234` 的站点数据会移除草稿。保存或导出到磁盘的文件独立于浏览器。
- `Ctrl+O` 打开文档，`Ctrl+S` 保存。一个浏览器配置文件同时只允许一个窗口编辑。

## 服务管理

```bash
systemctl --user status jitword-local.service
systemctl --user restart jitword-local.service
journalctl --user -u jitword-local.service
loginctl show-user "$(id -un)" -p Linger
```

服务和桌面入口分别安装到用户的 systemd 配置目录和应用菜单目录。运行文件在 `~/.local/share/jitword-local`，其中附带上游 SDK 的授权及说明文件。
