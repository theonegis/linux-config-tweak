"""One dpkg snapshot per quiet period. Existing .path units own the switches."""
import fcntl
import json
from pathlib import Path
import subprocess
import time

from .engine import put

STATUS = Path('/var/lib/dpkg/status')
STATE = Path.home()/'.local/state/desktop-appearance-manager/packages'
# Keep these aligned with the inputs of each builder, including shared inputs.
INPUTS = {
    'comp': ('cosmic-comp',),
    'bennu': ('bennu',),
    'panel': ('cosmic-panel',),
    'files': ('cosmic-files',),
    'tabler': ('cosmic-applets',),
    'wifi': ('cosmic-applets',),
    'drag': ('libinput10:amd64', 'cosmic-comp'),
    'history': ('cosmic-applets',),
    'notifications': ('cosmic-notifications',),
    'warp': ('warp-terminal', 'libwayland-client0:amd64'),
    'wechat': ('wechat', 'fonts-noto-color-emoji', 'libfontconfig1:amd64'),
    'terminal': ('cosmic-term','fcitx5','cosmic-comp'),
    'picker': ('cosmic-launcher',),
}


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


def publish(packages, stamp, root):
    # A removal is a change too. Never notify a builder while unpacking.
    changed = []
    for target, names in INPUTS.items():
        values = {n: packages.get(n) for n in names}
        if any(v and v.split('\t')[0] in ('unpacked', 'half-installed', 'half-configured')
               for v in values.values()):
            continue
        if put(root/target, json.dumps(values, sort_keys=True).encode()):
            changed.append(target)
    # General policies also need same-version reinstall and unknown app events.
    put(root/'general', json.dumps(stamp).encode())
    return changed


def schedule():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        while True:
            start = generation()
            time.sleep(4)
            if start != generation():
                continue
            versions = snapshot()
            if start != generation():
                continue
            targets = publish(versions, start, STATE)
            print('软件包输入变化', ', '.join(targets) or '无')
            if start == generation():
                return
