# 登录时再加载 input-remapper

适用于单用户 COSMIC 工作站，主账户 UID 为 1000，未启用 linger，已启用 input-remapper.service 和发行版的 input-remapper-autoload.desktop。其他账户先登录时不会启动该服务。安装前核对本机用户编号和发行版规则。

开机阶段的设备事件会并行运行多个 Python 控制程序，此时尚无会话配置。本地 udev 规则保留原有过滤条件，在用户总线出现后才处理新增设备。系统服务在用户运行目录就绪前跳过默认启动请求，用户管理器启动时通过 Wants 再请求服务。桌面自启动加载已连接的键盘和预设。登录界面使用原始按键。只延后首次启动，退出登录不会主动停止系统服务。

在本目录使用 `sudo /usr/bin/python3 -I -B install.py` 安装，用同一命令加 `--remove` 还原。两者都只重新加载配置，保留当前运行中的键盘映射。下次开机核验可用 `journalctl -b -o short-monotonic -u input-remapper.service -u user@1000.service -u cosmic-greeter.service`。登录后确认内外键盘 Caps 和窗口切换，重新插拔外接键盘验证自动加载。

同名本地规则优先于系统软件包中的规则。更新 input-remapper 后再次运行安装命令可检查上游规则是否变化，若内容不匹配需先检查差异。不会修改厂商文件。
