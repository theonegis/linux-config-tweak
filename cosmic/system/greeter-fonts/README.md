# COSMIC 登录专用字体

此处的字体配置配合 [greeter-us](../greeter-us/) 的系统登录入口使用。只对用户名为 `cosmic-greeter` 的进程生效。锁屏、用户桌面和应用继续读取各自原来的字体配置。保留主题、图标、壁纸和源字体权限。

COSMIC 的 Rust 字体加载器 fontdb 会按配置目录扫描文件。在本机限定目录后，登录界面只读 30 个字体文件。目录里只放链接，包含 OPPO Sans、Inter、Fira Sans、Noto CJK、Noto Color Emoji、常见符号、数学符号、图标字体及部分其他文字的后备字体。语言覆盖范围针对本机的中英文登录界面，特殊文字的用户名可能需要其他字体。

## 预检和安装

在本目录操作。预检应在真实系统用户环境下运行，确保系统文件属主可见。依赖系统 Python 3、fontconfig、本机字体以及 DAM 保存的 OPPO Sans 字体。预检和测试只使用临时目录。

```sh
/usr/bin/python3 -I -B install.py --check
/usr/bin/python3 -B -m unittest -v test_fonts
sudo /usr/bin/python3 -I -B install.py install
/usr/bin/python3 -I -B install.py verify
```

预检会核对每个源字体路径的属主和权限，并通过 fc-list 核验实际字体清单。本机系统 OPPO Sans 目录由个人账户持有，使用 `/var/lib/dam-appearance/fonts/OPPOSans` 的管理员备份。没有给登录用户开放私人字体。安装只创建 `/usr/local/lib/dam-greeter-fonts/`，包含 `select.sh`、`fonts.conf` 和 `fonts/`。

需要同步启用 greeter-us 的新版登录入口。它在调用登录程序前加载 `select.sh`。脚本确认身份、清单中所有文件都可读且未另设 FONTCONFIG_FILE 时才选用专用配置。缺少字体时沿用原来的字体搜索行为。下次进入登录界面时生效，勿在工作中重启登录服务。

## 验证和回退

若本机 Cargo 已缓存 fontdb 0.23.0 和 ttf-parser 0.25.1，可离线运行 Rust 验证，检查所加载文件和中日韩、英数、符号、图标及 emoji 样本字形。计时只反映字体库扫描，不能作为实际开机提速。

```sh
TEST_FONTDB=1 /usr/bin/python3 -B -m unittest -v test_fonts
```

下次开机后查看字体读取错误数，结合实际登录界面确认效果。只核对登录用户，避免计入桌面应用。

```sh
journalctl -b --no-pager _UID="$(id -u cosmic-greeter)" --grep='Failed to load .*fonts.*Permission denied'
```

执行 `sudo /usr/bin/python3 -I -B install.py restore` 可移除此配置。只移除内容、权限及链接均与当前版本相符的安装，保留第三方改动。其他启动优化和字体文件保持原样。
