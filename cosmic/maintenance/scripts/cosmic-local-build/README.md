# COSMIC 用户级自动构建

顶栏网络按钮按 cosmic-applets 的已安装版本匹配，三指拖动和四指横滑按 libinput10、cosmic-comp 的已安装版本及本地手势补丁内容匹配。四指左滑向 dam-window.service 发送 USR1，右滑发送 RTMIN+1，分别沿同一窗口列表前进和后退。四指竖向手势由 COSMIC 处理。系统包更新后、登录后和每六小时，用户级 systemd 服务会核验构建文件。版本及校验值都匹配时不会重新编译。首次构建需要网络、APT 源码索引和数 GB 临时空间。

软件源提供对应版本的源码和工具。脚本在用户缓存内编译并测试，成功后才发布。源码结构改变、缺少依赖或测试失败时，下一次启动会选择系统原版。更新后新版本在小程序或桌面下次启动时加载。不会强制注销。

## 手势对照

新版本先编译发行版原始手势识别代码，测试三指快拖、慢拖、间距变化、长按、四指横滑和双指滚动。全部符合预期时跳过 `drag.patch`，沿用发行版库。若测试报告行为差异，则应用补丁并重新编译，六项都通过后才能发布。测试无法编译或进程异常时停止构建。四指切换窗口是独立的个人定制。可用 `dam logs drag` 核对。

## 查看状态

```sh
systemctl --user list-timers 'cosmic-local-build*'
journalctl --user -u cosmic-local-build@wifi -u cosmic-local-build@drag -n 60
~/.local/lib/cosmic-local-build/resolve wifi
~/.local/lib/cosmic-local-build/resolve drag
```

## 立即检查和重试

```sh
systemctl --user start cosmic-local-build@wifi.service cosmic-local-build@drag.service
```

## 关闭自动检查

```sh
systemctl --user disable --now cosmic-local-build@{wifi,drag}.{path,timer}
```

关闭检查不会卸载已编译的版本。原有启动脚本保存在 previous 目录。可在注销前用以下命令恢复原来按固定版本匹配的启动方式。

```sh
install -m755 ~/.local/lib/cosmic-local-build/previous/cosmic-comp ~/.local/bin/cosmic-comp
install -m755 ~/.local/lib/cosmic-local-build/previous/launch ~/.local/lib/colloid-wifi/launch
```

## Tabler 顶栏

相邻 cosmic-extensions/cosmic-tabler-icons 项目的 install.py 部署 cosmic-local-build@tabler.service.d/tabler.conf，复用此处的 path 和 timer。该实例单独运行已安装的 maintenance/maintain.py，不调用通用 build 或 resolve。使用 `dam run tabler` 检查，`dam logs tabler` 查看构建和回退记录。原版回退直接调用 /usr/bin，避免套用独立的 Wi-Fi 或通知入口。

## 合成器、文件管理器和面板

相邻 cosmic-extensions/cosmic-auto-build 项目的 install.py 为 comp、files 和已安装的 panel 部署独立的 service 覆盖配置，复用同一套 path 和 timer。用 `dam run comp`、`dam run files` 手动检查，或用 `dam logs comp`、`dam logs files` 查看记录。构建失败或版本不匹配时，启动器直接使用系统原版。任务不会退出正在运行的桌面、面板或文件管理器。

`cosmic-local-build@panel` 通过 `cosmic-auto-build/maintain.py panel` 按源包版本重建输入法和弹窗补丁。启动器会验证包版本、补丁及程序状态。用 `dam run panel` 手动检查，`dam logs panel` 查看日志，`dam disable panel` 暂停自动维护。
