"""Ordered builder definitions. Keep independent service switches and locks."""
RECIPES = {
    'dam-policy@terminal': (('cosmic-term', 'fcitx5', 'cosmic-comp'),
        '%h/.local/bin/dam maintain-policy terminal'),
    'dam-policy@picker': (('cosmic-launcher',),
        '%h/.local/bin/dam maintain-policy picker'),
    'cosmic-local-build@wifi': (('cosmic-applets',),
        '%h/.local/lib/cosmic-local-build/build wifi'),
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
    'desktop-repair@history': (('cosmic-applets',),
        '%h/.local/lib/desktop-repair/maintain history'),
    'desktop-repair@notifications': (('cosmic-notifications',),
        '%h/.local/lib/desktop-repair/maintain notifications'),
    'cosmic-local-build@panel': (('cosmic-panel',),
        '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py panel'),
    'cosmic-local-build@bennu': (('bennu',),
        '/usr/bin/python3 -B -m dam.bennu'),
}

BUILD = {unit: command for unit, (_, command) in RECIPES.items()}
INPUTS = {unit.split('@')[1]: deps for unit, (deps, _) in RECIPES.items()}
