#!/usr/bin/python3 -I
"""Delay input-remapper on a single-user COSMIC workstation."""
from pathlib import Path
import os
import subprocess
import sys

RULE = Path('/etc/udev/rules.d/99-input-remapper.rules')
SERVICE = Path('/etc/systemd/system/input-remapper.service.d/70-dam-login.conf')
LOGIN = Path('/etc/systemd/system/user@1000.service.d/70-dam-input-remapper.conf')
VENDOR = Path('/usr/lib/udev/rules.d/99-input-remapper.rules')
ORIGINAL = 'ACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_PATH}!="platform-sound", ATTRS{phys}!="input-remapper*", RUN+="/bin/input-remapper-control --command autoload --device $env{DEVNAME}"'
FILES = {
    RULE: '# The desktop autostart loads all presets once the user session is available.\n'
          + ORIGINAL.replace('ENV{ID_PATH}', 'TEST=="/run/user/1000/bus", ENV{ID_PATH}') + '\n',
    SERVICE: """[Unit]
# Skip the default.target request before the real user has logged in.
After=user-runtime-dir@1000.service
ConditionPathExists=/run/user/1000
""",
    LOGIN: """[Unit]
# Try again at user login, before the desktop autoloads the presets.
Wants=input-remapper.service
After=input-remapper.service
""",
}


def reload_rules():
    subprocess.run(['/usr/bin/systemctl', 'daemon-reload'], check=True)
    subprocess.run(['/usr/bin/udevadm', 'control', '--reload-rules'], check=True)


def main():
    if os.geteuid() != 0 or sys.argv[1:] not in ([], ['--remove']):
        sys.exit('Run as root with no argument to install or --remove to restore.')
    remove = bool(sys.argv[1:])
    if not remove:
        rules = [s for s in VENDOR.read_text().splitlines() if s and not s.startswith('#')]
        if rules != [ORIGINAL]:
            sys.exit('Vendor rule changed. Review before installing.')
        if not Path('/etc/xdg/autostart/input-remapper-autoload.desktop').is_file():
            sys.exit('Missing session autoload.')
    for path, content in FILES.items():
        if path.is_symlink() or (path.exists() and path.read_text() != content):
            sys.exit(f'Keeping existing local override: {path}')
    changed = []
    try:
        for path, content in FILES.items():
            if remove and path.exists():
                path.unlink()
                changed.append(path)
            elif not remove and not path.exists():
                path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                with path.open('x') as out:
                    changed.append(path)
                    out.write(content)
                    os.fchmod(out.fileno(), 0o644)
        if not remove:
            subprocess.run(['/usr/bin/udevadm', 'verify', str(RULE)], check=True)
            subprocess.run(['/usr/bin/systemd-analyze', 'verify', '--man=no',
                            'input-remapper.service', 'user@1000.service'], check=True)
        reload_rules()
    except Exception:
        for path in reversed(changed):
            if remove:
                path.write_text(FILES[path])
            else:
                path.unlink()
        reload_rules()
        raise


if __name__ == '__main__':
    main()
