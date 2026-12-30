"""One dpkg snapshot per quiet period. Existing .path units own the switches."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import time

from .engine import put
from .recipes import INPUTS

STATUS = Path('/var/lib/dpkg/status')
STATE = Path.home()/'.local/state/desktop-appearance-manager/packages'
INFO = Path('/var/lib/dpkg/info')
EXTRA = ('cosmic-greeter','cosmic-workspaces','fcitx5','wps-office','cosmic-session')
POLICIES = {
    'report': tuple(sorted(set(EXTRA).union(*INPUTS.values()))),
    'session': ('cosmic-session','cosmic-settings-daemon','locales'),
    'cursor': ('cosmic-comp','bibata-cursor-theme','libxcursor1:amd64'),
    'theme': ('cosmic-settings','cosmic-settings-daemon','cosmic-theme'),
    'fonts': ('fontconfig','fontconfig-config','libfontconfig1:amd64','cosmic-settings'),
    'flatpak': ('flatpak','fontconfig','xdg-desktop-portal-cosmic'),
    'fcitx': ('fcitx5','fcitx5-data','fcitx5-rime','wowtype','im-config'),
    'app-profiles': ('qq','linuxqq','wemeet','wemeetapp','chatgpt','aurora-pdf','wordcraft'),
    'icons': ('cosmic-icons','cosmic-applets','cosmic-panel','cosmic-files','colloid-icon-theme'),
    'wowtype': ('fcitx5','fcitx5-data','fcitx5-rime','wowtype','librime1t64'),
    'boot': ('systemd-boot','kernelstub','pop-default-settings'),
    'shell': ('zsh','zsh-common'),
    'mirrors': ('apt','pop-default-settings','ubuntu-keyring'),
    'performance': ('systemd','systemd-sysv','cosmic-greeter','input-remapper'),
}


def installed_stamp(name, value):
    # dpkg replaces .list even on same-version reinstall.
    if not value or not value.startswith('installed\t'):
        return value
    try:
        st = (INFO/(name+'.list')).stat()
    except FileNotFoundError:
        return value
    return [value, st.st_ino, st.st_mtime_ns]


def snapshot():
    rows = subprocess.check_output([
        '/usr/bin/dpkg-query', '-W',
        '-f=${binary:Package}\\t${db:Status-Status}\\t${Version}\\t${source:Version}\\n'
    ], text=True, timeout=30)
    result = dict(line.split('\t', 1) for line in rows.splitlines())
    if 'dpkg' not in result:
        raise ValueError('无法取得完整的软件包清单')
    return result


def generation():
    st = STATUS.stat()
    return st.st_ino, st.st_size, st.st_mtime_ns


def installing():
    # Observe dpkg/apt advisory locks without ever acquiring a system lock.
    try:
        locks = {parts[5] for line in Path('/proc/locks').read_text().splitlines()
                 if len(parts := line.split()) >= 6}
        for name in ('lock','lock-frontend'):
            try:
                st = (STATUS.parent/name).stat()
            except FileNotFoundError:
                continue
            if f'{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}' in locks:
                return True
    except OSError:
        pass
    return False


def publish(packages, stamp, root):
    # A removal is a change too. Never notify a builder while unpacking.
    changed = []
    # Shared dependencies use one .list stat per snapshot, even on reinstall.
    stamps = {}
    for target, names in (INPUTS | POLICIES).items():
        values = {n: packages.get(n) for n in names}
        if any(v and v.split('\t')[0] in ('unpacked', 'half-installed', 'half-configured')
               for v in values.values()):
            continue
        for n,v in values.items():
            if n not in stamps:
                stamps[n] = installed_stamp(n,v)
        data = {n:stamps[n] for n in names}
        if put(root/target, json.dumps(data, sort_keys=True).encode()) and target in INPUTS:
            changed.append(target)
    return changed


def schedule():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        while True:
            start = generation()
            time.sleep(4)
            if start != generation() or installing():
                continue
            versions = snapshot()
            if start != generation() or installing():
                continue
            targets = publish(versions, start, STATE)
            print('软件包输入变化', ', '.join(targets) or '无')
            if start == generation() and not installing():
                return
