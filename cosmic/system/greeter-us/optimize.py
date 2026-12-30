"""Upgrade an existing DAM greeter in place without touching the running session."""
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

ADMIN = 0
HERE = Path(__file__).resolve().parent
GUARD = Path('/usr/local/lib/desktop-appearance-manager/greeter.py')
BACKUP = Path('/var/lib/dam-appearance/before-login-speedup')


def module(name, script):
    spec = importlib.util.spec_from_file_location(name, script)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


greeter = module('greeter', HERE / 'install.py')
fonts = module('fonts', HERE.parent / 'greeter-fonts/install.py')

# Both previously shipped recipes, plus the currently installed appearance guard.
KNOWN = {
    **greeter.PREVIOUS_RECIPES,
    'greeter.py': {'6dd710fd8f4831b8c2d0ff655139a5d87aad38a29ccee432303bd741963edbdf'},
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def paths():
    d = greeter.DEST
    return [d / f for f in ('build', 'install.py', 'greeter-us', 'inputs',
                            'checksums', 'cosmic-greeter')] + [greeter.LOCK, GUARD]


def snapshot():
    data = {}
    for path in paths():
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != ADMIN or info.st_mode & 0o022
                or path.resolve() != path):
            raise ValueError(f'保留非标准文件 {path}')
        data[path] = path.read_bytes(), stat.S_IMODE(info.st_mode)
    return data


def plan():
    g = greeter
    g.change_command(g.CONFIG.read_text(), g.COMMAND, g.COMMAND)
    g.check_system_entries()
    if (g.DEST / 'layout.patch').is_symlink() or (g.DEST / 'layout.patch').read_bytes() != (HERE / 'layout.patch').read_bytes():
        raise ValueError('现有布局补丁已更改')
    old = snapshot()
    for parent in (*fonts.DEST.parents, BACKUP.parent):
        fonts.trusted(parent, 0)
    fonts.check_sources()
    if fonts.DEST.exists() or fonts.DEST.is_symlink():
        fonts.verify(fonts.DEST)
    binary, inputs, checksums = g.check_build(g.OUT)
    src = [(HERE / 'build').read_bytes(), (HERE / 'install.py').read_bytes(),
           binary, inputs, checksums, g.launcher(g.DEST, login=True),
           g.launcher(g.DEST), (HERE.parent / 'greeter.py').read_bytes()]
    modes = (0o644, 0o644, 0o644 if binary == b'native\n' else 0o755,
             0o644, 0o644, 0o755, 0o755, 0o644)
    new = dict(zip(paths(), zip(src, modes), strict=True))
    for path, (data, _) in old.items():
        if path.name in KNOWN and data != new[path][0] and sha(data) not in KNOWN[path.name]:
            raise ValueError(f'保留本地修改 {path}')
    # Do not back up a mismatched executable as a valid rollback image.
    sums = ''.join(g.digest(path, path.read_bytes()) for path in g.SYSTEM)
    sums += g.digest('greeter-us', old[g.DEST / 'greeter-us'][0])
    if sums.encode() != old[g.DEST / 'checksums'][0]:
        raise ValueError('现有登录构建的校验清单不匹配')
    return old, new


def update(old, new):
    for path, (data, mode) in new.items():
        if old[path] == (data, mode):
            continue
        if path.is_symlink() or path.read_bytes() != old[path][0]:
            raise ValueError(f'文件正在变更 {path}')
        greeter.write(path, data, mode)
    if snapshot() != new:
        raise ValueError('写入结果与预期不符')


def backup(old, new):
    if BACKUP.exists() or BACKUP.is_symlink():
        raise ValueError(f'已有备份，保留 {BACKUP}')
    with tempfile.TemporaryDirectory(dir=BACKUP.parent) as tmp:
        folder = Path(tmp) / 'previous'
        folder.mkdir(mode=0o700)
        info = {'fonts': fonts.DEST.exists(), 'files': {}}
        for i, (path, (data, mode)) in enumerate(old.items()):
            (folder / str(i)).write_bytes(data)
            info['files'][str(path)] = [mode, sha(data), sha(new[path][0])]
        (folder / 'manifest.json').write_text(json.dumps(info))
        folder.rename(BACKUP)


def rollback():
    if BACKUP.is_symlink() or BACKUP.stat().st_uid != ADMIN or BACKUP.stat().st_mode & 0o077:
        raise ValueError('备份目录权限异常')
    info = json.loads((BACKUP / 'manifest.json').read_text())
    now = snapshot()
    previous = {}
    for i, path in enumerate(paths()):
        mode, before, after = info['files'][str(path)]
        data = (BACKUP / str(i)).read_bytes()
        if sha(data) != before or sha(now[path][0]) not in (before, after):
            raise ValueError(f'文件已更新，保留 {path}')
        previous[path] = data, mode
    update(now, previous)
    if not info['fonts']:
        fonts.restore(fonts.DEST)


def install():
    old, new = plan()
    if old == new and fonts.DEST.exists():
        print('已安装当前版本')
        return
    fonts.preflight()
    backup(old, new)
    try:
        fonts.install(fonts.DEST)
        update(old, new)
        if not greeter.current():
            raise ValueError('更新后登录程序未通过构建验证')
    except BaseException:
        rollback()
        raise
    print('登录优化已安装，下次开机生效。备份位于', BACKUP)


def main(action):
    if action in ('--check', 'verify'):
        old, new = plan()
        fonts.preflight()
        if action == 'verify' and (old != new or not fonts.DEST.exists()):
            raise ValueError('尚未安装当前版本')
        print('已核对登录配置、程序版本、入口、字体和维护脚本')
        return
    if os.geteuid() != 0 or action not in ('install', 'restore'):
        sys.exit('普通用户可用 --check 或 verify，install 和 restore 需要管理员权限')
    os.umask(0o022)
    with GUARD.with_name('build.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == 'install':
            install()
        else:
            rollback()
            print('已恢复优化前的登录程序和维护脚本')


if __name__ == '__main__':
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else '')
    except (ValueError, OSError) as error:
        sys.exit(str(error))
