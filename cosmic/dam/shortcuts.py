"""Merge managed key combinations into COSMIC's RON map without executing actions."""
from pathlib import Path
import os
import re
import stat

from .engine import put

ENTRY = Path('com.system76.CosmicSettings.Shortcuts/v1/custom')
PROFILE = Path('.config/desktop-appearance-manager/shortcuts.ron')
QUICKSHOT = ('.local/bin/cosmic-quickshot', '.local/lib/cosmic-quickshot/cosmic-quickshot')
TOKEN = re.compile(r'\s+|//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[a-zA-Z0-9_]+|.', re.S)
PAIRS = {'(': ')', '[': ']', '{': '}'}


def entries(text):
    """Yield key and action spans, ignoring delimiters in strings and nested RON."""
    tokens = [t for t in TOKEN.finditer(text)
              if not t[0].isspace() and not t[0].startswith(('//', '/*'))]
    if not tokens or tokens[0][0] != '{' or tokens[-1][0] != '}':
        raise ValueError('快捷键文件不完整')
    stack, row = [], []
    for token in tokens[1:]:
        s = token[0]
        if s in ('"', '/'):
            raise ValueError('快捷键字符串或注释不完整')
        if not stack and (s == ',' or token is tokens[-1]):
            if row:
                yield row
                row = []
            continue
        if s in PAIRS:
            stack.append(PAIRS[s])
        elif s in PAIRS.values() and (not stack or s != stack.pop()):
            raise ValueError('快捷键括号不匹配')
        row.append(token)
    if stack or row:
        raise ValueError('快捷键条目不完整')


def parse(text):
    result = {}
    for row in entries(text):
        # A binding is a struct followed by a colon and an action.
        depth = 0
        split = []
        for i, tok in enumerate(row):
            if tok[0] in PAIRS:
                depth += 1
            elif tok[0] in PAIRS.values():
                depth -= 1
            elif depth == 0 and tok[0] == ':':
                split.append(i)
        if len(split) != 1 or split[0] + 1 == len(row):
            raise ValueError('快捷键映射格式有误')
        i = split[0]
        key = ''.join(t[0] for t in row[:i])
        mods = re.search(r'[(,]modifiers:\[([a-zA-Z,]*)\]', key)
        symbol = re.search(r'[(,]key:(?:Some\()?"([^"]+)"', key)
        if not mods or (not symbol and 'key:' in key and 'key:None' not in key):
            raise ValueError('无法识别组合键，保留原文件')
        ident = (frozenset(filter(None, mods[1].split(','))), symbol[1] if symbol else '')
        if ident in result:
            raise ValueError('组合键重复，保留原文件')
        result[ident] = (tuple(t[0] for t in row[i+1:]), row[0].start(),
                         row[i+1].start(), row[-1].end())
    return result


def merge(text, policy):
    actual, wanted = parse(text), parse(policy)
    if not wanted:
        raise ValueError('托管快捷键清单为空')
    edits, missing = [], []
    for ident, (action, begin, start, end) in wanted.items():
        if ident not in actual:
            missing.append('    ' + policy[begin:end] + ',\n')
        elif actual[ident][0] != action:
            edits.append((*actual[ident][2:], policy[start:end]))
    if missing:
        # Insert before existing entries so a missing trailing comma is harmless.
        pos = next(t.end() for t in TOKEN.finditer(text) if t[0] == '{')
        edits.append((pos, pos, '\n' + ''.join(missing)))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    final = parse(text)
    if any(final[k][0] != v[0] for k, v in {**actual, **wanted}.items()):
        raise ValueError('快捷键合并校验失败')
    return text, len(wanted), len(missing) + sum(a != b for a, b, _ in edits)


def load(home):
    dest = home / '.config/cosmic' / ENTRY
    profile = home / PROFILE
    for path in (dest, profile):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('仅处理普通快捷键文件')
    old = dest.read_bytes() if dest.exists() else None
    new, total, changed = merge(old.decode() if old is not None else '{}\n',
                                profile.read_text().replace('@HOME@', str(home)))
    return dest, old, new.encode(), total, changed


def check(home):
    try:
        _, _, _, total, changed = load(home)
        return ('系统快捷键', f'{total-changed}/{total}', f'{total}/{total}')
    except (ValueError, OSError):
        return ('系统快捷键', '需检查', '清单匹配')


def maintain(home):
    dest, old, new, total, changed = load(home)
    if changed:
        if old is not None:
            put(home / '.local/state/desktop-appearance-manager/backup/shortcuts.previous', old)
        if (dest.read_bytes() if dest.exists() else None) != old:
            raise ValueError('快捷键正在编辑，请稍后重试')
        put(dest, new, stat.S_IMODE(dest.stat().st_mode) & 0o777 if old is not None else 0o600)
    for rel in QUICKSHOT:
        path = home / rel
        saved = home / '.local/lib/desktop-appearance-manager/helpers' / rel
        if not path.exists() and not path.is_symlink() and saved.is_file():
            put(path, saved.read_bytes(), 0o755)
            print('已恢复截图工具', path.name)
    return f'系统快捷键共 {total} 组，已恢复 {changed} 组'
