"""Ordered builder definitions. Keep independent service switches and locks."""
FCITX = ('fcitx5', 'fcitx5-modules:amd64', 'libfcitx5core7:amd64',
         'libfcitx5config6:amd64', 'libfcitx5utils2:amd64')
RECIPES = {
    'dam-policy@terminal': (('cosmic-term', 'fcitx5', 'cosmic-comp'),
        '%h/.local/bin/dam maintain-policy terminal'),
    'cosmic-local-build@drag': (('libinput10:amd64', 'cosmic-comp'),
        '%h/.local/lib/cosmic-local-build/build drag'),
    'cosmic-local-build@tabler': (('cosmic-applets',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-tabler-icons/maintenance/maintain.py'),
    'cosmic-local-build@comp': (('cosmic-comp',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py comp'),
    'cosmic-local-build@files': (('cosmic-files',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py files'),
    'desktop-repair@warp': (('warp-terminal', 'libwayland-client0:amd64'),
        '%h/.local/lib/desktop-repair/maintain warp'),
    'desktop-repair@wechat': (('wechat', 'fonts-noto-color-emoji', 'libfontconfig1:amd64'),
        '%h/.local/lib/desktop-repair/maintain wechat'),
    'desktop-repair@notifications': (('cosmic-notifications',),
        '%h/.local/lib/desktop-repair/maintain notifications'),
    'cosmic-local-build@panel': (('cosmic-panel',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py panel'),
    'cosmic-local-build@bennu': (('bennu',),
        '/usr/bin/python3 -B -m dam.bennu'),
    'cosmic-local-build@fcitx-tray': (FCITX + ('librsvg2-2:amd64',),
        '/usr/bin/python3 -B -m dam.fcitx_modules fcitx-tray'),
    'cosmic-local-build@fcitx-wps': (FCITX + (
        'libxcb-util1:amd64', 'libxcb-ewmh2:amd64', 'libxcb-icccm4:amd64',
        'libxcb-keysyms1:amd64', 'libxcb-randr0:amd64', 'libxcb-xinerama0:amd64',
        'libwayland-client0:amd64', 'libwayland-cursor0:amd64', 'libpango-1.0-0:amd64'),
        '/usr/bin/python3 -B -m dam.fcitx_modules fcitx-wps'),
    'cosmic-local-build@privacy': (('cosmic-panel', 'pipewire-bin', 'wireplumber',
        'xdg-desktop-portal', 'xdg-desktop-portal-cosmic', 'systemd', 'flatpak'),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-privacy/maintain.py'),
    'cosmic-local-build@workspaces': (('cosmic-workspaces',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-icon-fix/maintenance/maintain.py'),
}

BUILD = {unit: command for unit, (_, command) in RECIPES.items()}
INPUTS = {unit.split('@')[1]: deps for unit, (deps, _) in RECIPES.items()}
