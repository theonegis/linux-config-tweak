# COSMIC 登录与锁屏 US 标签

登录界面和锁屏共用 `cosmic-greeter`。本补丁在 `ActiveLayout::name()` 中将无变体的 `us` 显示为 `US`，保留 `us (intl)`、其他布局和实际 XKB 标识。构建时检查两个界面仍调用这个函数，并编译运行显示与布局值测试。

## 在本机安装

在本目录操作。若还没有匹配的 `out/`，先用普通用户执行 `./build`。构建针对本机 Pop!_OS 26.04 x86_64，需要启用匹配的 APT 源码索引、发行版开发库、编译工具和约 6 GiB 的临时空间。构建工具和源码从 APT 下载，Cargo 离线使用源码包内的依赖。

```sh
/usr/bin/python3 -I install.py --check
sudo /usr/bin/python3 -I install.py enable
```

安装器保留发行版文件。它会备份并更新 `/etc/greetd/cosmic-greeter.toml` 的默认会话命令，将登录入口指向 `/usr/local/lib/dam-greeter-us/`，并为通过 PATH 启动的 COSMIC 锁屏安装 `/usr/local/bin/cosmic-greeter`。遇到未知的启动命令或已有的第三方入口时会停止。安装时请确保信任本地代码和构建结果，登录和锁屏都会处理凭据。

如果暂时没有系统权限，普通用户可运行 `/usr/bin/python3 -I install.py enable-lock`，仅在本账户的 `~/.local/bin` 和 `~/.local/lib/dam-greeter-us` 安装锁屏版本。系统安装后，个人入口自动转交给系统版本。单独的个人版本不自动重建。

锁屏进程在桌面会话启动时加载。正常注销再登录即可重新加载锁屏。重启后两个入口都会重新加载。不要在工作中重启显示管理器，以免中断桌面会话。

## DAM 自动维护

系统安装会注册 `dam-greeter-us.path` 和 `dam-greeter-us.timer`，监视 dpkg 状态、系统登录程序及启动脚本，开机两分钟和此后每六小时复查。版本、程序、补丁和构建脚本校验都匹配时跳过编译。任务以 systemd 临时低权限账户在独立临时目录编译，固定的管理员发布脚本再校验文件和版本，原子替换文件。自动维护使用系统目录中的配方，不读取个人目录。仓库中的配方变更后，需重新构建并运行安装命令。

更新后若系统程序与本地构建不匹配，启动时会回退到发行版程序。新源码尚未可用、补丁冲突或编译失败时可在 DAM 查看日志。任务不会重启正在运行的登录或锁屏进程。

```sh
dam tasks
dam logs greeter-us
dam run greeter-us
```

## 恢复

系统恢复会停用触发器、移除系统锁屏入口并还原登录命令。其他登录配置保留，备份位于 `/usr/local/lib/dam-greeter-us/before.toml`。如无法图形登录，可用 Ctrl+Alt+F3 进入文本终端，执行下面的恢复命令后重启。

```sh
sudo /usr/bin/python3 -I install.py restore
```

如果使用过个人入口，可用普通用户执行 `/usr/bin/python3 -I install.py restore-lock` 将其移除。
