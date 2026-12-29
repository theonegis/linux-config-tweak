# WPS 文字、表格、演示选项面板

仅支持已验证的 Linux x86-64 版 WPS Office 12.1.2.30327.AK.preread.sw。三个编辑组件共用 KxOptionsDlg，各自使用不同的导航控件。用户启动脚本通过 LD_PRELOAD 载入 options.so，检查可执行文件、Qt 对话框类名 KxOptionsDlg 和亮色调色板后，应用 options.inc 中的局部样式表。沿用原有控件和布局。系统目录、WPS 皮肤文件和文档设置均不改动。

完全退出 WPS 后重新启动生效。临时使用原版可执行 WPS_NATIVE_OPTIONS=1 wps。长期关闭可在本目录的上一级创建空文件 options.so.disabled，然后完全退出并重开 WPS。删除该空文件可重新启用。WPS 升级后启动脚本自动跳过加载，请先验证新版兼容性。

构建使用 g++ 和 Qt 5.15 开发头文件。运行 sh build.sh，或设置 QT5_INCLUDE 指向包含 QtCore、QtGui 和 QtWidgets 的目录。生成的 options.so 不直接链接系统 Qt。先在隔离环境验证，确认无误后再替换用户目录中的库。

## KvArc 风格

本地选项样式借鉴 KvArc 的浅灰工作区、白色内容区和浅色边框，主操作使用 WPS 蓝色。复选框、单选框和下拉箭头图形为单独绘制的 SVG，位于 ~/.local/lib/wps-xwayland/arc-art/。构建会写入当前用户的图形目录路径。移至其他账户时需要复制该目录并在新账户下重新构建。无需安装 Kvantum。

仅替换选项面板样式库，沿用原启动器的缩放、鼠标指针和 Fcitx 配置。修订颜色选择器等 WPS 自绘控件保留原样。
