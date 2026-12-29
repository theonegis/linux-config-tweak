# COSMIC 登录图标

登录账户使用 Colloid 和 Colloid-Dark，缺失的彩色图标沿用 Colloid-Light。用户头像与桌面账户的图标目录不变。

单色 SVG 与本机 Noctalia 风格顶栏同源，来自 Tabler Icons 3.63.0 的 outline 版本，24 单位画布、1.9 描边。许可见 LICENSE。36 个电池状态、6 个网络状态与关机图标来自 cosmic-tabler-icons 的 build/icons。其余 10 个使用同一版本的 apps、accessible、keyboard、users、moon、rotate-clockwise、check、lock、eye-off、eye，保留 libcosmic 的符号着色。名称以 cosmic-greeter 1.12.0 和配套 libcosmic 的 secure_input 为准。

由 system/install-appearance.sh 随现有登录外观规则部署。dam-greeter.service 会先降权为 cosmic-greeter，再将资源写入该账户的三个主题下的 dam-login 目录，并优先查询此目录。原有主题索引备份为各主题旁的 index.theme.before-dam-login。维护无需重新编译登录程序。注销后或下次开机显示。

本机还原时先将 /usr/local/lib/desktop-appearance-manager/greeter.py.before-dam-login 恢复为 greeter.py，再以 cosmic-greeter 身份将 ~/.local/share/icons 下 Colloid、Colloid-Light、Colloid-Dark 的 index.theme.before-dam-login 分别恢复为 index.theme。恢复前应确认这些文件没有其他后续改动。此前生成的 dam-login 目录不会再参与主题查找。
