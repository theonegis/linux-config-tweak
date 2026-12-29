"""Colloid aliases for COSMIC subpages and auxiliary windows."""
import os
import re
from pathlib import Path

# These are icon names in NoDisplay settings entries, not 24 separate apps.
SETTINGS = {
    'about': 'help-about',
    'appearance': 'preferences-desktop-theme',
    'applications': 'preferences-desktop-applications',
    'date-and-time': 'preferences-system-time',
    'default-applications': 'preferences-desktop-default-applications',
    'displays': 'preferences-desktop-display',
    'dock': 'dock',
    'input-devices': 'preferences-desktop-peripherals',
    'x11-applications-compatibility': 'x11',
    'mouse': 'preferences-desktop-mouse',
    'network-and-wireless': 'preferences-system-network',
    'panel': 'panel',
    'power-and-battery': 'preferences-system-power-management',
    'region-and-language': 'preferences-desktop-locale',
    'startup-applications': 'preferences-system-startup',
    'system-and-accounts': 'preferences-system-users',
    'time-and-language': 'preferences-system-time',
    'touchpad': 'preferences-desktop-touchpad',
    'users': 'preferences-system-users',
    'vpn': 'preferences-system-network-vpn',
    'window-management': 'preferences-system-windows',
    'wired': 'network-wired',
    'wireless': 'nm-device-wireless',
    'workspaces': 'preferences-desktop-workspaces',
}

# Each row covers an executable and its possible window or icon names.
WINDOWS = [
    ('/usr/libexec/xdg-desktop-portal-cosmic', 'preferences-system-sharing',
     'com.system76.CosmicPortal CosmicPortal xdg-desktop-portal-cosmic org.freedesktop.impl.portal.desktop.cosmic'),
    ('/usr/libexec/xdg-desktop-portal-gtk', 'preferences-system-sharing',
     'org.freedesktop.impl.portal.desktop.gtk xdg-desktop-portal-gtk'),
    ('/usr/bin/cosmic-osk', 'input-keyboard', 'com.system76.CosmicOSK cosmic-osk'),
    ('/usr/bin/cosmic-settings', 'gnome-settings', 'com.system76.CosmicSettings'),
    ('/usr/bin/gcr-viewer', 'preferences-certificates', 'gcr-viewer'),
    ('/usr/bin/gcr-viewer-gtk4', 'preferences-certificates', 'org.gnome.GcrViewerGtk4 gcr-viewer-gtk4'),
    ('/usr/bin/xdg-user-dirs-gtk-update', 'system-file-manager', 'user-dirs-update-gtk xdg-user-dirs-gtk-update'),
    ('/usr/libexec/nm-openvpn-auth-dialog', 'preferences-system-network-vpn', 'nm-openvpn-auth-dialog'),
    ('/usr/bin/pinentry-gnome3', 'pinentry', 'pinentry-gnome3 pinentry-x11'),
    ('/usr/libexec/gcr-prompter', 'gcr-password', 'gcr-prompter'),
    ('/usr/bin/tether-gtk', 'preferences-kde-connect', 'io.github.zackb.tether net.jeedup.Tether tether-gtk'),
    ('/usr/bin/tether-dialog', 'preferences-kde-connect', 'tether-dialog'),
    ('/usr/bin/texdoctk', 'texstudio', 'texdoctk'),
    ('/opt/FlClash/FlClash', 'clash', 'flclash-url-handler FlClash'),
    ('/usr/bin/evince-previewer', 'document-print-preview', 'evince-previewer org.gnome.Evince-previewer'),
    ('~/.local/bin/magnetar-peek', 'evince', 'com.magnetaros.Peek magnetar-peek'),
]

# Match real auxiliary windows without registering a new visible app or MIME handler.
DIALOGS = {
    'com.system76.CosmicPortal': ('COSMIC Portal', '桌面共享与权限', 'xdg-desktop-portal-cosmic'),
    'org.gnome.GcrViewerGtk4': ('Certificate Viewer', '证书查看器', 'gcr-viewer-gtk4'),
    'nm-openvpn-auth-dialog': ('VPN Authentication', 'VPN 身份验证', ''),
    'tether-dialog': ('Tether', 'Tether', ''),
    'pinentry-gnome3': ('Passphrase Entry', '密码输入', 'pinentry-x11'),
}
NO_ICON = ('gcr-viewer', 'user-dirs-update-gtk', 'flclash-url-handler', 'texdoctk')


def autostart_icons(folder, directory, put):
    # COSMIC Settings reads the autostart entry, not the application launcher.
    # "fcitx" also names a monochrome tray icon at common settings sizes.
    for filename, source, icon in (
        ('org.fcitx.Fcitx5.desktop', 'fcitx', 'colloid-fcitx-app'),
        ('FlClash.desktop', 'clash', 'clash'),
    ):
        entry = directory / filename
        image = folder / (source + '.svg')
        if entry.is_symlink() or not entry.is_file() or not image.is_file():
            continue
        data = entry.read_bytes()
        section = re.search(rb'(?ms)^\[Desktop Entry\]\r?\n.*?(?=^\[|\Z)', data)
        if not section:
            continue
        body = section.group()
        current = re.search(rb'(?m)^Icon[ \t]*=([^\r\n]*)', body)
        if current and current[1].strip() not in (b'', source.encode(), icon.encode()):
            continue
        alias = folder / (icon + '.svg')
        if not os.path.lexists(alias):
            put(alias, link=image.name)
        if alias.resolve() != image.resolve():
            continue
        field = b'Icon=' + icon.encode()
        if current:
            updated = body[:current.start()] + field + body[current.end():]
        else:
            header, rest = body.split(b'\n', 1)
            updated = header + b'\n' + field + (b'\r\n' if header.endswith(b'\r') else b'\n') + rest
        if updated != body:
            put(entry, data[:section.start()] + updated + data[section.end():])


def install(icons, apps, put):
    folder = icons/'Colloid-Light/apps/scalable'
    system = Path('/usr/share/applications')
    autostart_icons(folder, Path(os.getenv('XDG_CONFIG_HOME') or Path.home()/'.config')/'autostart', put)

    def alias(name, target):
        dest = folder/(name+'.svg')
        source = target+'.svg'
        if (folder/source).is_file() and not os.path.lexists(dest):
            put(dest, link=source)

    # Avoid the monochrome 32px device/action icon also called "printer".
    name = 'system-config-printer.desktop'
    app_icon = 'colloid-printer-app'
    if (system/name).is_file() and (folder/'printer.svg').is_file():
        alias(app_icon, 'printer')
        dest = apps/name
        if not os.path.lexists(dest):
            original = (system/name).read_bytes()
            if b'\nIcon=printer\n' in original:
                put(dest, original.replace(b'\nIcon=printer\n', b'\nIcon=colloid-printer-app\n', 1))

    if (system/'com.system76.CosmicSettings.desktop').exists():
        for suffix, target in SETTINGS.items():
            alias('preferences-'+suffix, target)

    for program, target, names in WINDOWS:
        if not os.access(Path(program).expanduser(), os.X_OK) or not (folder/(target+'.svg')).is_file():
            continue
        for name in names.split():
            alias(name, target)
            filename = name+'.desktop'
            path = apps/filename
            if name in DIALOGS:
                if os.path.lexists(path) or any((d/filename).exists() for d in (system, Path('/usr/local/share/applications'))):
                    continue
                label, zh, wm = DIALOGS[name]
                content = (f'[Desktop Entry]\nType=Application\nName={label}\nName[zh_CN]={zh}\n'
                           f'NoDisplay=true\nIcon={target}\nTryExec={program}\nExec={program}\n')
                if wm:
                    content += f'StartupWMClass={wm}\n'
                put(path, content.encode())
            elif name in NO_ICON and not path.is_symlink():
                source = path if path.exists() else system/filename
                if not source.is_file():
                    continue
                data = source.read_bytes()
                if (b'NoDisplay=true' in data and data.startswith(b'[Desktop Entry]\n')
                        and not re.search(rb'(?m)^Icon\s*=', data)):
                    put(path, data.replace(b'[Desktop Entry]\n', f'[Desktop Entry]\nIcon={target}\n'.encode(), 1))
