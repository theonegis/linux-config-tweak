# Colloid Tabler 图标主题

用户级主题 `Colloid-Tabler` 继承 [Colloid](https://github.com/vinceliuice/Colloid-icon-theme) 的彩色图标，用 [Tabler Outline](https://tabler.io/icons) 补充常用的单色操作、设备、位置和状态图标。无需修改系统源码、运行后台进程或安装 DAM。

## 重装后使用

1. 在 Ubuntu 或 Pop!_OS 上准备依赖，使用系统 Python 3.11 或以上版本。

   ```sh
   sudo apt install python3 python3-gi gir1.2-gtk-4.0 python3-pil librsvg2-2 libcairo2 gtk-update-icon-cache
   ```

2. 先安装标准版 Colloid 和常用应用。如果已有 `Colloid/index.theme`，直接跳到下一步。全新系统可按 [Colloid 安装说明](https://github.com/vinceliuice/Colloid-icon-theme#installation) 安装到用户目录，避免覆盖现有定制主题。仓库不重复保存父主题。

3. 在当前用户的桌面会话内检查和安装。不要用 sudo 运行主题工具。

   ```sh
   cd ~/Developer/linux-config-tweak/colloid-tabler-icons
   /usr/bin/python3 -B theme.py audit
   /usr/bin/python3 -B theme.py install
   ```

   默认写入 `~/.local/share/icons/Colloid-Tabler`，遵循 `XDG_DATA_HOME`。安装先在临时目录生成并检查，再替换本工具管理的旧版。它会保留父主题、启动项和桌面设置。若检测到手工修改或同名非托管目录，先停止并保留现场。

4. COSMIC 使用 DAM 时，在 `~/.config/desktop-appearance-manager/profile.toml` 的 `[appearance]` 中设定 `icons = "Colloid-Tabler"`，运行 `dam maintain-policy theme`。隐私指示器优先读取本主题的麦克风、摄像头、屏幕、截图、鼠标和扬声器线框图标。

   GNOME 中先记下原主题名，再用 Tweaks 的外观设置选择 Colloid-Tabler，或执行下列命令。

   ```sh
   gsettings get org.gnome.desktop.interface icon-theme
   gsettings set org.gnome.desktop.interface icon-theme 'Colloid-Tabler'
   ```

5. **可选**。若 `audit` 提示「建议改用」，看过清单后可统一修正这些启动项，再复查。

   ```sh
   /usr/bin/python3 -B theme.py bind
   /usr/bin/python3 -B theme.py audit
   ```

   例如，旧配置可能让 ibisOffice 借用 LibreOffice 的图标，Input Remapper 借用 KDE 输入法图标。QQ、微信和腾讯会议有些版本指定了图标绝对路径。工具只为已识别的启动项调整主段的 `Icon=`，不替换被借用的公共图标。系统条目会生成用户副本，已有用户条目会保留启动命令、翻译和右键操作。恢复信息保存在 `${XDG_STATE_HOME:-~/.local/state}/Colloid-Tabler/launchers`，请勿提交。

   用户副本优先于系统条目，切换其他主题仍会生效。应用升级、卸载或更换主题前可先 `unbind`。已有 Unite 专属别名会在主题内解析。若有外部程序持续改写同一启动项，避免同时使用 `bind`。有些会话需重新启动应用或重新登录来刷新图标。

## 图标和尺寸

- Aurora Dict、AuroraPDF、AuroraTex、BiliMusic 保留原品牌图案。安装时按不透明度至少 50% 的可见主体测量，忽略透明留白和浅阴影。按比例缩放并居中，长边占画布 87.5%，即 64 像素画布上 56 像素。非正方形图案保留宽高比。
- [手绘 SVG](artwork.svg) 中 32 个图标共用 56 × 56 的圆角底板和轻阴影。包括 WordCraft、ibisOffice、Input Remapper、FlClash、Flectar Mail、Skykeep 系列、COSMIC 工具等。ImageMagick 简化为星星与魔法帽。Prerex 和 TeXdoctk 原启动项没有图标名，分别使用关系图和排版字形。
- [单色名称表](symbolic.txt) 配合 145 个 Tabler 源图形，生成 222 个 `-symbolic` 名称，包含 33 个电池状态。安装时还生成 GTK 原生的 `.symbolic.png` 透明蒙版，让 DAM 等 GTK 应用按前景色绘制线框，避免将透明占位路径填成方块。单色目录的基准尺寸与蒙版像素尺寸一致，避免 GTK 3 将标题栏和菜单图标放大。其他桌面仍可读取 SVG。已有用户运行 `python3 -B theme.py refresh` 并重开应用即可。应用内嵌资源、直接读取的图片和某些托盘图标可能不随主题变化。
- [成对图标](pairs.txt) 用同一份线稿生成 29 个带 Colloid 圆角底板的彩色图标，命名为 `colloid-<原名去掉 -symbolic>-color`。安装时还会检查已安装应用在当前主题和 Colloid 父主题中的灰度 SVG，保留原图，另存带蓝色调的版本供需要彩色图标的应用选用。新增应用后可运行 `python3 -B theme.py refresh` 补充。8 个不使用 `-symbolic` 后缀的小部件名提供黑色线框和浅色轮廓。系统设置使用单色版本，监视器由 [DAM 启动脚本](https://github.com/theonegis/cosmic-extensions/tree/main/cosmic-dam/backend) 单独选择彩色版本。
- 对其他可见应用，优先使用 Colloid，缺失时尝试从本机的 GTK 图标搜索路径获取静态 SVG 或 PNG 并校准。找不到源图或文件不合要求时保留主题回退。新增应用或更新图标后重新执行 `install`。本机第三方图标、生成目录和缓存都不入库。

## 验证和移除

```sh
/usr/bin/python3 -B -m unittest -v
```

测试会核对 GTK 解析、SVG 渲染、图标占比和中心、非方形图案、启动项恢复及本地修改保护。在桌面上可用系统文件管理器和设置作参照，对照应用网格、Dock 和切换器。

先在 Tweaks 切回原图标主题，再执行以下命令。若启动项已被手工改动，工具会保留该项和恢复记录，需先核对差异。

```sh
/usr/bin/python3 -B theme.py unbind
/usr/bin/python3 -B theme.py uninstall
```

## 来源

- [Tabler Icons 3.63.0](https://github.com/tabler/tabler-icons) 的选用线框图标遵循 [MIT 许可](tabler/LICENSE)，电池电量和充电标记在此基础上扩展。
- 自研应用素材来自 Aurora-Dict、Aurora-PDF、Aurora-Tex 和 BiliMusic 的 Linux 图标，见 [原始声明](apps/NOTICE) 与 [Font Awesome 许可](apps/FONT-AWESOME-LICENSE.txt)。
- 尺寸校准逻辑改自 [Unite App Icons](https://github.com/theonegis/cosmic-extensions/blob/709ce57/unite-app-icons/normalize.py)。应用名称和商标归各自权利人所有，手绘图标为个人主题适配。

Dock 的「应用程序」入口是隐藏启动项。主题直接提供纯矢量的 `view-app-grid`，不依赖父主题中内嵌位图的 SVG。顶栏继续使用 Tabler 的 `view-app-grid-symbolic`。

### 自动补全

安装后运行 `python3 -B theme.py refresh` 可检查子主题清单，补齐缺少的受管文件并生成新应用的彩色备选图标。应用、图标来源和主题资源未变化时跳过生成。保留已存在的 Unite 别名，遇到本地改绘、未知文件或符号链接时停止，不改桌面启动命令。仅在首次安装或主动清理旧别名时使用 `install`。自动补全不切换当前主题。
