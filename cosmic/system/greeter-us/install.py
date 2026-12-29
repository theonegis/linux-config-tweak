"""Install and maintain the shared COSMIC login/lock label."""
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import tomllib

BASE = Path(__file__).resolve().parent
CONFIG = Path('/etc/greetd/cosmic-greeter.toml')
DEST = Path('/usr/local/lib/dam-greeter-us')
LOCK = Path('/usr/local/bin/cosmic-greeter')
UNITS = Path('/etc/systemd/system')
RUN = Path('/run/dam-greeter-us')
OUT = BASE / 'out'
STOCK = 'cosmic-greeter-start'
COMMAND = f'/usr/bin/env PATH={DEST}:/usr/bin:/bin /usr/bin/cosmic-greeter-start'
SYSTEM = (Path('/usr/bin/cosmic-greeter'), Path('/usr/bin/cosmic-greeter-start'))
SERVICE = 'dam-greeter-us.service'
TRIGGERS = ('dam-greeter-us.path', 'dam-greeter-us.timer')


def launcher(directory, local=False):
    # A per-user preview cedes control to the system installation, including
    # its restore command. Never consult user files from the system launcher.
    delegate = f"""if [ -d {DEST} ]; then
    if [ -x {LOCK} ]; then exec {LOCK} "$@"; fi
    exec /usr/bin/cosmic-greeter "$@"
fi
""" if local else ''
    return f"""#!/bin/sh
# DAM cosmic-greeter-us
{delegate}if [ -x {directory}/greeter-us ] && (cd {directory} && /usr/bin/sha256sum --check --status checksums); then
    exec {directory}/greeter-us "$@"
fi
exec /usr/bin/cosmic-greeter "$@"
""".encode()


def change_command(text, old, new):
    doc = tomllib.loads(text)
    session = doc['default_session']
    if session.get('user') != 'cosmic-greeter' or session.get('command') not in (old, new):
        raise ValueError('登录命令与预期不符，已保留原配置')
    if session['command'] == new:
        return text
    updated = text.replace(f'command = "{old}"', f'command = "{new}"', 1)
    session['command'] = new
    if tomllib.loads(updated) != doc:
        raise ValueError('无法只修改登录命令')
    return updated


def write(path, data, mode):
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        tmp = Path(work) / 'new'
        tmp.write_bytes(data)
        tmp.chmod(mode)
        tmp.replace(path)


def read_output(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError(f'构建文件无效 {path}')
        return stream.read(info.st_size)


def digest(name, data):
    return f'{hashlib.sha256(data).hexdigest()}  {name}\n'


def check_build(folder):
    inputs = read_output(folder / 'inputs', 4096)
    sums = read_output(folder / 'checksums', 4096)
    version = subprocess.check_output(['/usr/bin/dpkg-query', '-W', '-f=${source:Version}', 'cosmic-greeter'], text=True)
    system = ''.join(digest(p, p.read_bytes()) for p in SYSTEM)
    recipe = ''.join(digest(name, (BASE / name).read_bytes()) for name in ('layout.patch', 'build'))
    if inputs != (version + '\n' + system + recipe).encode():
        raise ValueError('系统版本或补丁已变化，需要重建')
    binary = read_output(folder / 'greeter-us', 256 * 1024 * 1024)
    if not (binary == b'native\n' or binary.startswith(b'\x7fELF')) or sums != (system + digest('greeter-us', binary)).encode():
        raise ValueError('本地构建校验失败')
    return binary, inputs, sums


def current():
    try:
        binary, _, _ = check_build(DEST)
        return os.access(DEST / 'greeter-us', os.X_OK) == (binary != b'native\n')
    except (ValueError, OSError):
        return False


def publish(directory, build):
    binary, inputs, sums = build
    write(directory / 'greeter-us', binary, 0o644 if binary == b'native\n' else 0o755)
    write(directory / 'inputs', inputs, 0o644)
    write(directory / 'checksums', sums, 0o644)


def prepare(directory):
    directory.mkdir(mode=0o755, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.geteuid() or directory.stat().st_mode & 0o022:
        raise ValueError(f'安装目录所有权或权限异常 {directory}')


def check_entry(path, data):
    if path.is_symlink() or (path.exists() and path.read_bytes() != data):
        raise ValueError(f'保留已有启动入口 {path}')


def user_lock(restore):
    home = Path.home()
    directory = home / '.local/lib/dam-greeter-us'
    entry = home / '.local/bin/cosmic-greeter'
    script = launcher('"$HOME/.local/lib/dam-greeter-us"', local=True)
    check_entry(entry, script)
    if restore:
        entry.unlink(missing_ok=True)
    else:
        build = check_build(OUT)
        prepare(directory)
        publish(directory, build)
        write(entry, script, 0o755)


def systemctl(*args):
    subprocess.run(['/usr/bin/systemctl', *args], check=True)


def upgrade_probe(check=False):
    """Replace only recognized maintenance scripts. Leave the login path untouched."""
    previous = {
        'install.py': '411b38aa3b2e89c4d05c6b8036b715944f24c7d22ffacc6c72d5a96f37724c1a',
        'build': '5b345d1e4278778829501d93ed8cb98b20de81475c950a225dacacf82788400c',
    }
    if not DEST.is_dir() or DEST.is_symlink():
        raise ValueError('未安装登录维护器')
    for path, expected in [(UNITS/SERVICE,(BASE/SERVICE).read_bytes()),
                           (DEST/'layout.patch',(BASE/'layout.patch').read_bytes()),
                           (DEST/'cosmic-greeter',launcher(DEST)),(LOCK,launcher(DEST))]:
        if path.is_symlink() or path.read_bytes()!=expected:
            raise ValueError(f'保留现有配置 {path}')
    changes = {}
    for name, known in previous.items():
        old = read_output(DEST/name, 128*1024)
        new = (BASE/name).read_bytes()
        if old != new:
            if hashlib.sha256(old).hexdigest()!=known:
                raise ValueError(f'保留本地修改 {name}')
            changes[name] = new
    if check:
        print('现有维护器可单独更新原生检测')
        return
    prepare(DEST)
    for name, content in changes.items():
        write(DEST/name, content, 0o644)
    systemctl('start','--no-block',SERVICE)


def apply(restore):
    if not CONFIG.is_file() or CONFIG.is_symlink():
        raise ValueError('未找到常规 COSMIC 登录配置文件')
    before = CONFIG.read_text()
    old, new = (COMMAND, STOCK) if restore else (STOCK, COMMAND)
    after = change_command(before, old, new)
    script = launcher(DEST)
    check_entry(LOCK, script)
    if restore:
        if (UNITS / SERVICE).exists():
            systemctl('disable', '--now', *TRIGGERS)
            systemctl('stop', SERVICE)
        LOCK.unlink(missing_ok=True)
    else:
        build = check_build(OUT)
        prepare(DEST)
        if before != after:
            write(DEST / 'before.toml', before.encode(), 0o600)
        for name in ('install.py', 'layout.patch', 'build'):
            write(DEST / name, (BASE / name).read_bytes(), 0o644)
        publish(DEST, build)
        write(DEST / 'cosmic-greeter', script, 0o755)
        for name in (SERVICE, *TRIGGERS):
            write(UNITS / name, (BASE / name).read_bytes(), 0o644)
        systemctl('daemon-reload')
        systemctl('enable', '--now', *TRIGGERS)
        write(LOCK, script, 0o755)
    if CONFIG.read_text() != before:
        raise ValueError('登录配置刚刚发生了变化，已停止')
    if after != before:
        write(CONFIG, after.encode(), stat.S_IMODE(CONFIG.stat().st_mode))
    print('已恢复系统登录和锁屏' if restore else '已启用登录、锁屏 US 标签及 DAM 自动维护')


if __name__ == '__main__':
    action = sys.argv[1] if len(sys.argv) == 2 else ''
    if action == '--check':
        check_build(OUT)
        change_command(CONFIG.read_text(), STOCK, COMMAND)
        check_entry(LOCK, launcher(DEST))
        print('登录、锁屏共用构建与系统版本、配置匹配')
    elif action == '--check-upgrade':
        upgrade_probe(check=True)
    elif action == 'upgrade-probe' and os.geteuid() == 0:
        upgrade_probe()
    elif action == 'needs-build':
        sys.exit(1 if current() else 0)
    elif action in ('enable-lock', 'restore-lock') and os.geteuid() != 0:
        user_lock(action == 'restore-lock')
    elif action == 'publish' and os.geteuid() == 0 and BASE == DEST:
        publish(DEST, check_build(RUN))
        print('DAM 已更新登录和锁屏 US 补丁')
    elif action in ('enable', 'restore') and os.geteuid() == 0:
        os.umask(0o022)
        apply(action == 'restore')
    else:
        sys.exit('检查使用 --check，当前用户锁屏使用 enable-lock / restore-lock，系统安装或恢复需管理员权限 enable / restore。')
