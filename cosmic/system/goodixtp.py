"""Privileged, standalone guard. No imports from the user's DAM installation."""
import configparser
import os
from pathlib import Path
import re
import stat
import tempfile


def plugins(text):
    cfg = configparser.ConfigParser(interpolation=None, delimiters=('=',))
    cfg.optionxform = str
    cfg.read_string(text)
    value = cfg.get('fwupd', 'DisabledPlugins', fallback='')
    if any(c in value for c in '\n#'):
        raise ValueError("Unsupported DisabledPlugins syntax")
    return [x.strip() for x in value.split(';') if x.strip()]


def patched(text):
    old = plugins(text)
    if 'goodixtp' in old:
        return text
    lines = text.splitlines(keepends=True)
    key = 'DisabledPlugins=' + ';'.join(old + ['goodixtp']) + '\n'
    section = None
    insert = None
    for i, line in enumerate(lines):
        if line.strip().startswith('['):
            section = line.strip()
            if section == '[fwupd]':
                insert = i + 1
        if section == '[fwupd]' and re.match(r'^\s*DisabledPlugins\s*=', line):
            lines[i] = key
            break
    else:
        if insert is None:
            lines.append('\n[fwupd]\n' + key)
        else:
            if not lines[insert - 1].endswith('\n'):
                lines[insert - 1] += '\n'
            lines.insert(insert, key)
    result = ''.join(lines)
    if plugins(result) != old + ['goodixtp']:
        raise ValueError("Could not safely merge DisabledPlugins")
    return result


def atomic(path, data, metadata=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            if metadata:
                os.fchown(tmp.fileno(), metadata.st_uid, metadata.st_gid)
                os.fchmod(tmp.fileno(), stat.S_IMODE(metadata.st_mode) & 0o640)
            os.fsync(tmp.fileno())
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def maintain(conf, backup):
    if conf.is_symlink() or (conf.exists() and not conf.is_file()):
        raise ValueError("Unexpected fwupd.conf file type")
    metadata = conf.stat() if conf.exists() else None
    data = conf.read_bytes() if metadata else b''
    new = patched(data.decode()).encode()
    if new == data:
        return False
    if metadata:
        atomic(backup, data)
    if conf.is_symlink() or (conf.stat() if conf.exists() else None) != metadata:
        raise RuntimeError("fwupd.conf changed while checking")
    atomic(conf, new, metadata)
    return True


if __name__ == '__main__':
    conf = Path('/etc/fwupd/fwupd.conf')
    try:
        changed = maintain(conf, Path('/var/lib/dam-goodixtp/previous.conf'))
        if 'goodixtp' not in plugins(conf.read_text()):
            raise ValueError('verify failed')
        info = conf.stat()
        stamp = Path('/run/dam-goodixtp/checked')
        stamp.write_text(f'{info.st_ino} {info.st_mtime_ns} {info.st_size}\n')
        stamp.chmod(0o644)
        print('goodixtp 已恢复禁用' if changed else 'goodixtp 已在禁用列表')
    except Exception as exc:
        # Never send possibly sensitive configuration lines to the journal.
        raise SystemExit('fwupd 配置检查失败，错误类型 ' + type(exc).__name__) from None
