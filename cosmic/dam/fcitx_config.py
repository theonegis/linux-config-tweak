"""Serialize only Fcitx file edits and reloads, not keyboard injection."""
from contextlib import contextmanager
import fcntl
import subprocess


@contextmanager
def locked(home):
    folder = home/'.local/state/desktop-appearance-manager'
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (folder/'fcitx.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def merged(home, original, owner):
    from .caps import trigger
    from .policy import field
    enabled = home/'.config/systemd/user/default.target.wants'
    data = original
    if owner == 'caps' or (enabled/'dam-caps.path').is_symlink():
        if data and b'[Hotkey' not in data and b'[Behavior]' in data:
            data += b'\n[Hotkey]\n'
        if owner == 'caps' or (data and b'[Hotkey' in data):
            data = trigger(data)
    if owner == 'fcitx' or (enabled/'dam-policy@fcitx.path').is_symlink():
        text = field((data or b'').decode(),'Behavior','ActiveByDefault','False')
        data = field(text,'Behavior','ShareInputState','Program').encode()
    return data


def reload_if(changed):
    if changed and subprocess.run(['fcitx5-remote','--check'],timeout=4,
                                  stdout=subprocess.DEVNULL).returncode == 0:
        subprocess.run(['fcitx5-remote','-r'],check=True,timeout=5)
