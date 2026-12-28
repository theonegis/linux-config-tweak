"""Maintain one option in COSMIC's RON input_touchpad entry."""
from pathlib import Path
import re

from .engine import put

ENTRY = Path('com.system76.CosmicComp/v1/input_touchpad')
DEFAULT = Path('/usr/share/cosmic') / ENTRY
FIELD = 'disable_while_typing'


def patched(text):
    # Inspect only top-level fields. Mask strings, keep original byte content.
    masked = re.sub(r'"(?:\\.|[^"\\])*"', lambda m: ' ' * len(m[0]), text)
    if '"' in masked or '/*' in masked or '//' in masked:
        raise ValueError('触摸板配置包含不支持的语法，保留原文件')
    source = masked.strip()
    if not (source.startswith('(') and source.endswith(')')):
        raise ValueError('无法识别触摸板配置')
    start = masked.index('(') + 1
    stack = []
    end = masked.rindex(')')
    pairs = {'(': ')', '[': ']', '{': '}'}
    value = None
    for pos in range(start, end + 1):
        ch = masked[pos]
        if pos == end and stack:
            raise ValueError('触摸板配置不完整')
        if not stack and (ch == ',' or pos == end):
            field = masked[start:pos]
            if re.match(r'\s*disable_while_typing\s*:', field):
                match = re.fullmatch(r'\s*disable_while_typing\s*:\s*(None|Some\(\s*(?:true|false)\s*\))\s*', field)
                if value or not match:
                    raise ValueError('防误触字段重复或格式异常')
                value = (start + match.start(1), start + match.end(1))
            start = pos + 1
        elif ch in pairs:
            stack.append(pairs[ch])
        elif ch in ')]}' and (not stack or stack.pop() != ch):
            raise ValueError('触摸板配置括号不匹配')
    if value:
        a, b = value
        return text[:a] + 'Some(true)' + text[b:]
    pos = masked.index('(') + 1
    return text[:pos] + FIELD + ':Some(true),' + text[pos:]


def maintain(home, default=DEFAULT):
    dest = home / '.config/cosmic' / ENTRY
    if dest.is_symlink():
        raise ValueError('保留符号链接')
    old = dest.read_bytes() if dest.exists() else None
    new = patched((old if old is not None else default.read_bytes()).decode()).encode()
    if new == old:
        return False
    if old is not None:
        put(home / '.local/state/desktop-appearance-manager/backup/input_touchpad.previous', old)
    if (dest.read_bytes() if dest.exists() else None) != old:
        raise ValueError('触摸板设置正在更改，稍后重试')
    return put(dest, new)


def checks(home):
    try:
        text = (home / '.config/cosmic' / ENTRY).read_text()
        dwt = '开启' if patched(text) == text else '待修复'
    except (ValueError, OSError):
        dwt = '待检查'
    try:
        info = Path('/etc/fwupd/fwupd.conf').stat()
        stamp = Path('/run/dam-goodixtp/checked').read_text().strip()
        valid = stamp == f'{info.st_ino} {info.st_mtime_ns} {info.st_size}'
    except OSError:
        valid = False
    return [('打字防误触', dwt, '开启'),
            ('goodixtp 探测', '配置已禁用' if valid else '待检查', '配置已禁用')]
