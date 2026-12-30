# COSMIC 动态电源

适用于 Pop!_OS 上的 system76-power。使用系统自带的 /usr/bin/python3 和 python3-dbus。
只安装当前用户的图形会话服务，不需要 sudo。此目录独立于 DAM。

## 策略

- 首次安装记录当前模式，将 Performance 切至 Balanced。已手动选择 Battery Life 时安装会停止。
- 每 5 秒读取一次系统 CPU 累计时间和供电状态。接电时整机 CPU 连续 3 次达到 40% 自动进入 Performance，连续 12 次不超过 20% 回到 Balanced。仅凭负载判定，不扫描进程或记录命令行。纯 GPU 工作不会触发提速。
- 电池供电或不能确认接入市电时不自动提速，已由服务提速的机器在下一次采样时回到 Balanced。服务停止时也会尝试撤回自己的提速。
- 检测到外部切换时放弃自动提速的控制权。手动 Performance 或 Battery Life 一直保留，切回 Balanced 后等 5 分钟再自动提速。相邻两次采样间切出再切回同一模式无法识别。需要固定 Balanced 时直接停用服务。
- 不写亮度或充电阈值。[system76-power 的 Balanced 实现](https://github.com/pop-os/system76-power/blob/master/src/daemon/profiles.rs) 可能[调低背光](https://github.com/pop-os/sysfs-class/blob/master/src/brightness.rs)。若屏幕亮度超过 40% 或键盘背光超过 50%，会暂缓双向切换。若在自动提速期间调高亮度，拔电后的回落也要等亮度重新符合条件。此时停止服务会保留当前模式。
- 通过系统总线读写 ActiveProfile，每次切换前复核模式与可见的应用请求。当前 [system76-power 实现](https://github.com/pop-os/system76-power/blob/master/src/daemon/mod.rs) 的 ActiveProfileHolds 返回空列表，且 HoldProfile 没有客户端退出时的自动释放逻辑。本服务不持有此类请求。其他应用申请与当前模式相同的模式时无法识别。

## 使用

在本目录执行下列命令。

```sh
/usr/bin/python3 -B -m unittest -v
./install.sh
systemctl --user status cosmic-dynamic-power.service
journalctl --user -u cosmic-dynamic-power.service -b
system76-power profile
```

暂停至下次登录或手动恢复。

```sh
systemctl --user stop cosmic-dynamic-power.service
systemctl --user start cosmic-dynamic-power.service
```

卸载并恢复首次安装前的模式。

```sh
./install.sh uninstall
```

备份仅存储原模式名，位于 `~/.local/lib/cosmic-dynamic-power/original-profile`。若当前为 Battery Life、亮度保护生效或需要在电池上还原 Performance，卸载会先停用服务并保留备份。待接电、亮度适合且已退出 Battery Life 后重试即可。
