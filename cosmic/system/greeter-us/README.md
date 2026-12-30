# COSMIC 登录优化与锁屏 US 标签

登录界面和锁屏共用 `cosmic-greeter`。本补丁在 `ActiveLayout::name()` 中将无变体的 `us` 显示为 `US`，保留 `us (intl)`、其他布局和实际 XKB 标识。构建时检查两个界面仍调用这个函数，并编译运行显示与布局值测试。

## 已安装 DAM 时升级登录性能

适用于已经部署本机 DAM 登录外观和 US 标签的环境。在此目录使用普通账户运行 `./build` 得到匹配的构建。构建使用 Rust 优化等级 2 和 16 个代码生成单元，保留登录数据协议和原图。可参考[离线解码测试](BENCHMARK.md)复查开销。

- 登录进程使用[独立字体清单](../greeter-fonts/)。缺少必需的字体时回到系统配置。桌面和锁屏沿用原有字体。
- 并行核对发行版和本地程序的完整哈希，任一校验失败仍回退到发行版。锁屏入口继续委托给系统安装。
- 开机最初 45 秒内，若确认文件变化触发了登录外观维护，且 50 秒定时器正在运行，合并到定时检查。手动运行、定时器停用或无法确认触发来源时仍会完整检查。
- 保留原有触发器、认证配置、开机动画、EFI 和恢复分区挂载方式。安装时不会关闭当前桌面或启动登录对话框。

核实本地代码和构建结果可信后执行，下次正常开机生效。

```sh
/usr/bin/python3 -I -B optimize.py --check
sudo /usr/bin/python3 -I -B optimize.py install
/usr/bin/python3 -I -B optimize.py verify
```

安装器在 `/var/lib/dam-appearance/before-login-speedup` 保存这次升级前的文件，拒绝覆盖已有备份。升级中校验失败时恢复上一版。手动撤销本次升级可用 `sudo /usr/bin/python3 -I -B optimize.py restore`，它会保留第三方后续改动并在发现冲突时停止。若出现登录问题，可从 Ctrl+Alt+F3 的文本终端操作。下方的 `install.py restore` 则用于退出整个 US 标签补丁。

### 验证开机耗时

执行 `/usr/bin/python3 -I -B boot-times.py` 比较最近 6 次启动。脚本只把固件和引导时间加到内核单调时间戳上，不累加并行服务。登录数据阶段使用用户枚举和会话目录两条日志作为近似边界。版本变化可能导致部分标记消失。整机耗时请在相同供电条件下，以按电源键到能看到密码框为准。主题初始化和系统进入图形目标都不能替代该时间。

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

### 原生布局标签检测

构建时先从匹配的官方源码提取 `ActiveLayout`，检查登录、锁屏使用同一方法，再编译运行三个布局用例。默认美式已显示 US、其余布局不变时跳过整个图形程序编译，并发布不可执行的 `native` 标记。启动器会直接运行系统版。仅在确认仍显示小写 us 时应用补丁并再次验证。布局接口异常或变体测试失败会终止构建。

系统级执行文件不会随用户目录中的 DAM 升级。旧版用户需按本文的构建与安装流程更新一次系统维护器。已安装的新维护器在后续版本更新后会复测。

已经安装原版 DAM 登录维护器时，可在本目录执行以下命令。仅更新已识别的两份维护脚本，并由现有系统服务在后台复测。保留当前登录程序、启动入口和认证配置。脚本存在本地修改时会停止。

```sh
/usr/bin/python3 -I -B install.py --check-upgrade
sudo /usr/bin/python3 -I -B install.py upgrade-probe
```
