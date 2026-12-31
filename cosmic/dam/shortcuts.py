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


# The compositor handles output geometry and focus; no helper is spawned on keypress.
ARROWS = ('Left', 'Right', 'Up', 'Down')
OUTPUT = {
    'SwitchOutput': '光标和焦点移到相邻屏幕，窗口留在原屏',
    'SendToOutput': '仅把当前窗口移到相邻屏幕，光标留在原屏',
    'MoveToOutput': '当前窗口和光标一起移到相邻屏幕',
    'workspace': '向左或向上切到上一工作区，向右或向下切到下一工作区',
    'Disable': '禁用这组快捷键',
}
DIGITS = {
    'zero': '0 → 工作区 1，1 → 工作区 2，依次到 9 → 工作区 10',
    'classic': '1–9 对应工作区 1–9，0 切到最后一个工作区',
    'Disable': '禁用这组快捷键',
}
SCREEN_GROUPS = {
    'super-ctrl': (('Super', 'Ctrl'), 'SwitchOutput', OUTPUT),
    'super-alt': (('Super', 'Alt'), 'SendToOutput', OUTPUT),
    'ctrl-alt': (('Ctrl', 'Alt'), 'MoveToOutput', OUTPUT),
    'digits': (('Super',), 'zero', DIGITS),
}


# Expose only known launch commands. The screen preset must not reset app choices.
APP_KEYS = {
    'files': ('Super', 'e', 'bennu'),
    'terminal': ('Super', 'Return', 'warp'),
    'browser': ('Super', 'b', 'chrome'),
    'settings': ('Super', 'i', 'settings'),
    'grid': ('Super', 'space', 'grid'),
    'search': ('Alt', 'space', 'light'),
}
LAUNCHERS = {
    'bennu': ('Bennu 文件管理器', 'bennu --show'),
    'warp': ('Warp Terminal', '@HOME@/.local/bin/warp-terminal'),
    'chrome': ('Google Chrome', 'google-chrome-stable'),
    'settings': ('COSMIC 系统设置', 'cosmic-settings'),
    'grid': ('Launcher · 应用网格', '@HOME@/.local/bin/cosmic-app-grid'),
    'light': ('Search Light', '@HOME@/.local/bin/cosmic-search-light'),
    'files': ('COSMIC 文件管理器', 'cosmic-files'),
}
APP_OPTIONS = {name: title for name, (title, _) in LAUNCHERS.items()}
APP_OPTIONS['Disable'] = '禁用此快捷键'
GROUPS = {**SCREEN_GROUPS, **{
    name: ((mod,), mode, APP_OPTIONS) for name, (mod, _, mode) in APP_KEYS.items()
}}


def bindings(group, mode):
    if group not in GROUPS or mode not in GROUPS[group][2]:
        raise ValueError('不支持的快捷键组合或动作')
    mods = GROUPS[group][0]
    if group in APP_KEYS:
        action = 'Disable' if mode == 'Disable' else f'Spawn("{LAUNCHERS[mode][1]}")'
        yield (frozenset(mods), APP_KEYS[group][1]), action
        return
    for key in ('0123456789' if group == 'digits' else ARROWS):
        if mode == 'Disable':
            action = mode
        elif mode == 'zero':
            action = f'Workspace({int(key)+1})'
        elif mode == 'classic':
            action = f'Workspace({key})' if key != '0' else 'LastWorkspace'
        elif mode == 'workspace':
            action = 'PreviousWorkspace' if key in ('Left', 'Up') else 'NextWorkspace'
        else:
            action = f'{mode}({key})'
        yield (frozenset(mods), key), action


def group_mode(actual, group, home=None):
    def matches(ident, action):
        if home is not None:
            action = action.replace('@HOME@', str(home))
        return ident in actual and ''.join(actual[ident][0]) == action

    for mode in GROUPS[group][2]:
        if all(matches(ident, action)
               for ident, action in bindings(group, mode)):
            return mode
    return None


def group_policy(group, mode):
    selection = [(group, mode)]
    if (group, mode) == ('all', 'recommended'):
        selection = [(g, spec[1]) for g, spec in SCREEN_GROUPS.items()]
    lines = []
    for name, choice in selection:
        for (_, key), action in bindings(name, choice):
            mods = ', '.join(GROUPS[name][0])
            lines.append(f'    (modifiers: [{mods}], key: "{key}"): {action},\n')
    return '{\n' + ''.join(lines) + '}\n'


def configure(home, group, mode):
    """Preflight both files. Only touch the requested combinations, even when upkeep is off."""
    wanted = group_policy(group, mode)
    allowed = {
        (frozenset(['Super']), 'space'): {'System(AppLibrary)'},
        (frozenset(['Alt']), 'space'): {'System(Launcher)'},
    }
    for name, (_, _, options) in GROUPS.items():
        for choice in options:
            for ident, action in bindings(name, choice):
                allowed.setdefault(ident, set()).update((action, action.replace('@HOME@', str(home))))
    writes = []
    for path in (home / PROFILE, home / '.config/cosmic' / ENTRY):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('仅处理普通快捷键文件')
        old = path.read_bytes() if path.exists() else None
        text = old.decode() if old is not None else '{}\n'
        current = parse(text)
        for ident in parse(wanted).keys() & current.keys():
            if ''.join(current[ident][0]) not in allowed[ident]:
                raise ValueError(f'{ident[1]} 已有其他自定义动作，保留原快捷键')
        policy = wanted if path == home / PROFILE else wanted.replace('@HOME@', str(home))
        new, _, changed = merge(text, policy)
        if changed:
            writes.append((path, old, new.encode()))
    for path, old, new in writes:
        current = path.read_bytes() if path.exists() else None
        if current == new:  # The path watcher may already have applied the profile.
            continue
        if current != old:
            raise ValueError('快捷键已被其他程序修改，请刷新核对')
        put(path, new, stat.S_IMODE(path.stat().st_mode) & 0o777 if old is not None else 0o600)
