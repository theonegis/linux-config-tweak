#!/usr/bin/python3
"""Rebuild only the optional WPS editor and X11 libraries, never user preferences."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SRC = Path(__file__).resolve().parent
LIB = Path.home()/'.local/lib/wps-xwayland'
OFFICE = Path('/opt/kingsoft/wps-office/office6')
OUTPUTS = ('options.so', 'options-theme.so', 'cursor.so', 'splash.so')
FILES = ('maintain.py', 'theme/build.sh', 'theme/style.cpp', 'theme/entry.cpp',
         'theme/options.inc', 'cursor/build.sh', 'cursor/cursor.c', 'splash/build.sh', 'splash/splash.cpp')
OLD = ('3604be76fd68ae6f7bc609bb77de5c918c364c3f482cf93393d3d926a0574258',
       '1cb8d8465112e1df8b7a7ecfda991bac6d3f219a7dd9388bf22e187a2ecbd1cd')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, data, mode=0o600):
    if path.is_symlink():
        raise ValueError(f'保留符号链接 {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data and path.stat().st_mode & 0o777 == mode:
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        new = Path(tmp)/'file'
        new.write_bytes(data)
        new.chmod(mode)
        new.replace(path)


def inputs():
    version = subprocess.check_output(['/usr/bin/dpkg-query', '-W', '-f=${binary:Package} ${db:Status-Status} ${Version}\n',
                                       'wps-office','libxcursor1:amd64','libxcb-render0:amd64',
                                       'libxcb1:amd64','libstdc++6:amd64','libc6:amd64'], text=True)
    if not all(' installed ' in line for line in version.splitlines()):
        raise ValueError('WPS 未完成安装')
    data = {'package': version, 'recipe': {f: digest(SRC/f) for f in FILES}}
    for name in ('wpsoffice', 'wps', 'et', 'wpp', 'libQt5WidgetsKso.so.5', 'libQt5GuiKso.so.5', 'libQt5CoreKso.so.5'):
        stat = (OFFICE/name).stat()
        data[name] = [stat.st_ino, stat.st_size, stat.st_mtime_ns]
    return data


def ready():
    try:
        state = json.loads((LIB/'ready.json').read_bytes())
        return (state['inputs'] == inputs() and
                all(not (LIB/f).is_symlink() and digest(LIB/f) == state['outputs'][f] for f in OUTPUTS))
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        return False


def check(root):
    env = dict(os.environ, LD_LIBRARY_PATH=str(OFFICE), LC_ALL='C')
    for f, symbol in zip(OUTPUTS, ('_ZN6kso_qt7QDialog4execEv', 'applyOptionsTheme', 'xcb_create_cursor', 'xcb_map_window')):
        exports = subprocess.check_output(['nm', '-D', '--defined-only', root/f], text=True)
        if not any(line.endswith(' T '+symbol) for line in exports.splitlines()):
            raise ValueError(f'{f} 缺少 {symbol}')
        result = subprocess.check_output(['ldd', '-r', root/f], env=env, text=True, stderr=subprocess.STDOUT)
        if 'not found' in result or 'undefined symbol' in result:
            raise ValueError(f'{f} 与当前运行库不兼容')
    for lib, symbol in [('Widgets', '_ZN6kso_qt7QDialog4execEv'), ('Core', '_ZNK6kso_qt11QMetaObject9classNameEv')]:
        if symbol.encode() not in subprocess.check_output(['nm','-D','--defined-only',OFFICE/f'libQt5{lib}Kso.so.5']):
            raise ValueError(f'WPS Qt 接口已变 {lib}')
    preload = f"{root/'options.so'}:{root/'cursor.so'}:{root/'splash.so'}"
    subprocess.run(['/usr/bin/true'], check=True, env=dict(os.environ, LD_BIND_NOW='1', LD_PRELOAD=preload))


def qt_headers():
    supplied = os.getenv('QT5_INCLUDE')
    system = Path('/usr/include/x86_64-linux-gnu/qt5')
    if supplied or (system/'QtWidgets/QDialog').is_file():
        return str(supplied or system)
    cache = Path.home()/'.cache/wps-xwayland/qt5'
    headers = cache/'usr/include/x86_64-linux-gnu/qt5'
    if not (headers/'QtWidgets/QDialog').is_file():
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            subprocess.run(['apt-get','download','qtbase5-dev:amd64'], cwd=tmp, check=True)
            deb, = Path(tmp).glob('*.deb')
            subprocess.run(['dpkg-deb','-x',deb,cache], check=True)
    return str(headers)


def maintain():
    if not (OFFICE/'wps').exists():
        print('WPS 未安装，跳过')
        return
    if ready():
        try:
            check(LIB)
            print('WPS 选项、光标和启动页校验通过')
            return
        except (ValueError, subprocess.SubprocessError):
            (LIB/'ready.json').unlink()
    before = inputs()
    with tempfile.TemporaryDirectory(dir=LIB) as tmp:
        stage = Path(tmp)
        env = dict(os.environ, QT5_INCLUDE=qt_headers())
        for component, target in [('theme','options.so'), ('cursor','cursor.so'), ('splash','splash.so')]:
            subprocess.run(['sh', SRC/component/'build.sh', stage/target], check=True, env=env)
        check(stage)
        state = dict(inputs=before, outputs={f:digest(stage/f) for f in OUTPUTS})
        if inputs() != before:
            raise ValueError('WPS 在构建期间发生变化')
        for f in OUTPUTS:
            put(LIB/f, (stage/f).read_bytes(), 0o755)
        put(LIB/'ready.json', json.dumps(state, sort_keys=True).encode())
        print('WPS 选项、光标和启动页已重建，下次启动生效')


def enroll():
    launch = LIB/'launch'
    if launch.is_symlink() or digest(launch) not in (*OLD, digest(SRC/'launch')):
        raise ValueError('请先安装 WPS 适配，保留自定义启动器')
    maintain()
    for f in FILES:
        put(LIB/'maintenance'/f, (SRC/f).read_bytes(), 0o644)
    put(launch, (SRC/'launch').read_bytes(), 0o755)


if __name__ == '__main__':
    if sys.argv[1:] == ['--valid']:
        sys.exit(0 if ready() else 1)
    with (LIB/'.maintenance.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if sys.argv[1:] == ['--install']:
            enroll()
        elif not sys.argv[1:]:
            maintain()
        else:
            sys.exit('Expected --install or --valid')
