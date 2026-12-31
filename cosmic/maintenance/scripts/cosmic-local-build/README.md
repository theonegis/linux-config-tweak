# COSMIC 用户级自动构建

顶栏网络按钮由 Tabler 维护。三指拖动、四指滑动、五指捏合按 libinput10、cosmic-comp 的已安装版本及本地手势补丁内容匹配。四指横滑由 COSMIC 原生处理。系统包更新后、登录后和每六小时，用户级 systemd 服务会核验构建文件。版本及校验值都匹配时不会重新编译。首次构建需要网络、APT 源码索引和数 GB 临时空间。

软件源提供对应版本的源码和工具。脚本在用户缓存内编译并测试，成功后才发布。源码结构改变、缺少依赖或测试失败时，下一次启动会选择系统原版。更新后新版本在小程序或桌面下次启动时加载。不会强制注销。

## 手势对照

在 `cosmic-settings workspaces` 将工作区方向设置为「水平」。这样工作区总览的缩略图排在顶部，四指左右滑动由 COSMIC 切换工作区。手势安装和自动更新都保留个人的工作区设置。

四指上滑打开工作区总览（Super+A），下滑通过 `dam-window.service` 的 `RTMIN+2` 信号调用 COSMIC 的最小化接口。没有焦点窗口时不操作其他窗口。沿用 COSMIC 首次移动的方向判定，纵向累计位移至少 60 个 libinput 单位且超过横向位移的 1.5 倍，松手时执行一次。取消、短滑、横滑均不会额外触发操作。

本机 GXTP7863:00 27C6:01E0 Touchpad 使用五个有效触点，两两间距的均方根相对起始值缩小至少 20% 时打开自定义 Launcher（应用网格），增大至少 20% 时显示桌面。松手时执行一次，取消、整手平移、旋转都不触发。直接调用本机 Super+Space、Super+D 对应的 `~/.local/bin/cosmic-app-grid` 和 `~/.local/bin/cosmic-show-desktop`，不模拟按键。修改快捷键不会改变手势动作。

构建前分别测试双指滚动、三指拖动、四指滑动和五指捏合。五指测试从真实协议的模拟按下和松开事件开始，覆盖同时落指和第五指较晚落下。此触控板没有压力或接触尺寸轴，libinput 默认只将 `BTN_TOOL_QUINTTAP` 视为手指数溢出。`contacts.patch` 仅在本机型号上，收到触碰信号且确认有五个真实活动槽时将其计为五指。构建按测试结果分别应用 `drag.patch`、`contacts.patch` 和 `five.patch`，重新验证后才发布。编译或测试进程异常时停止。三项补丁都不需要时直接使用发行版库。

已有 DAM 手势服务及启动入口的本机，在仓库根目录运行 `cosmic/switch/install-gestures` 单独升级。脚本仅在安装期间临时保留待替换文件，成功后清理，只重启切换窗口服务。注销再登录后合成器才会载入新手势库。执行 `dam run drag` 重新核验，`dam logs drag` 查看日志，`~/.local/lib/desktop-appearance-manager/previous-window --check` 只读查看最小化支持、焦点和工作区窗口数量。

## 查看状态

```sh
systemctl --user list-timers 'cosmic-local-build*'
journalctl --user -u cosmic-local-build@drag -n 60
~/.local/lib/cosmic-local-build/resolve drag
```

## 立即检查和重试

```sh
systemctl --user start cosmic-local-build@drag.service
```

## 关闭自动检查

```sh
systemctl --user disable --now cosmic-local-build@drag.{path,timer}
```

关闭检查不会卸载已编译的版本。原有启动脚本保存在 previous 目录。可在注销前用以下命令恢复原来按固定版本匹配的启动方式。

```sh
install -m755 ~/.local/lib/cosmic-local-build/previous/cosmic-comp ~/.local/bin/cosmic-comp
```

## Tabler 顶栏

相邻 cosmic-extensions/cosmic-tabler-icons 项目的 install.py 部署 cosmic-local-build@tabler.service.d/tabler.conf，复用此处的 path 和 timer。该实例单独运行已安装的 maintenance/maintain.py，不调用通用 build 或 resolve。使用 `dam run tabler` 检查，`dam logs tabler` 查看构建和回退记录。原版回退直接调用 /usr/bin，避免套用独立的 Wi-Fi 或通知入口。

## 合成器、文件管理器和面板

相邻 cosmic-extensions/cosmic-auto-build 项目的 install.py 为 comp、files 和已安装的 panel 部署独立的 service 覆盖配置，复用同一套 path 和 timer。用 `dam run comp`、`dam run files` 手动检查，或用 `dam logs comp`、`dam logs files` 查看记录。构建失败或版本不匹配时，启动器直接使用系统原版。任务不会退出正在运行的桌面、面板或文件管理器。

`cosmic-local-build@panel` 通过 `cosmic-auto-build/maintain.py panel` 按源包版本重建输入法和弹窗补丁。启动器会验证包版本、补丁及程序状态。用 `dam run panel` 手动检查，`dam logs panel` 查看日志，`dam disable panel` 暂停自动维护。
