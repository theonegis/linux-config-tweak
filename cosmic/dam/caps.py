"""Guard the existing Caps-WowType mapping for the laptop keyboard only."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

from .engine import put
from . import shortcuts

DEVICE = 'AT Translated Set 2 keyboard'
NAME = 'Caps-WowType'
BASE = Path('.config/input-remapper-2')
CONFIG = BASE / 'config.json'
PRESET = BASE / 'presets' / DEVICE / (NAME + '.json')
FCITX = Path('.config/fcitx5/config')
BACKUP = Path('.local/state/desktop-appearance-manager/backup/caps')
RELOAD = Path('.local/state/desktop-appearance-manager/caps-reload-pending')
BUS = ('busctl', '--system', '--auto-start=no', 'call', 'inputremapper.Control',
       '/inputremapper/Control', 'inputremapper.Control')
MACRO = 'if_tap(modify(KEY_LEFTCTRL,key(KEY_SPACE)),key(KEY_CAPSLOCK),300)'
# Only a real Super release after a mapped Tab produces the commit signal.
SUPER_HOLD = 'set(dampicker,0).hold(KEY_LEFTMETA).if_eq($dampicker,1,key(KEY_F16))'
SUPER_TAB = 'set(dampicker,1).hold(KEY_F18)'
ALT_TAB = 'KEY_F17'
ALT_MAPPED = 'set(damalt,1).hold(KEY_F17)'
ALT_HOLD = 'set(damalt,0).hold(KEY_LEFTALT).if_eq($damalt,1,key(KEY_F15))'
ORIGIN = '0c64c979fda14716c05663b585a0cbd9'


def read(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('拒绝修改非普通文件 ' + str(path))
    return path.read_bytes() if path.exists() else None


def trigger(data):
    """Restore Ctrl+Space without replacing other Fcitx trigger keys."""
    if data is None:
        return None  # Fcitx's built-in defaults include Control+space.
    text = data.decode()
    sections = list(re.finditer(r'(?m)^\[Hotkey/TriggerKeys\][ \t]*$', text))
    if not sections:
        if not re.search(r'(?m)^\[Hotkey\]', text):
            raise ValueError('无法识别 Fcitx 配置')
        return data + b'\n[Hotkey/TriggerKeys]\n0=Control+space\n'
    if len(sections) != 1:
        raise ValueError('重复的 Fcitx 快捷键配置')
    pos = sections[0].end()
    body = text[pos:].split('\n[', 1)[0]
    entries = re.findall(r'(?m)^(\d+)\s*=[ \t]*([^\n]*)', body)
    if any(v.strip().lower() == 'control+space' for _, v in entries):
        return data
    used = {int(i) for i, _ in entries}
    index = next(i for i in range(len(used)+1) if i not in used)
    return (text[:pos] + f'\n{index}=Control+space' + text[pos:]).encode()


def is_caps(item):
    combo = item.get('input_combination')
    if not isinstance(combo, list) or not all(isinstance(x, dict) for x in combo):
        raise ValueError('无法识别 input-remapper 组合键')
    return len(combo) == 1 and combo[0].get('type') == 1 and combo[0].get('code') == 58


def window_keys(home, preset, origin):
    """Consume Tab on the built-in keyboard only after COSMIC has its aliases."""
    profile = home / shortcuts.PROFILE
    desktop = home / '.config/cosmic' / shortcuts.ENTRY
    if not profile.is_file() or not desktop.is_file():
        return
    policy, live = (shortcuts.parse(p.read_text().replace("@HOME@", str(home))) for p in (profile, desktop))
    def picker_bound(mods, symbol, arg):
        combo = (frozenset(mods), symbol)
        cmd = f'"{home}/.local/bin/dam-window-picker {arg}"'
        return (combo in policy and combo in live and
                live[combo][0] == policy[combo][0] == ('Spawn', '(', cmd, ')'))

    for mod, code, key, sym in [('Alt', 56, ALT_TAB, 'XF86Launch8'),
                                ('Super', 125, SUPER_TAB, 'XF86Launch9')]:
        primary = (frozenset([mod]), 'Tab')
        if primary not in policy or primary not in live or policy[primary][0] != live[primary][0]:
            continue
        variants = ([], [mod], ['Shift'], [mod, 'Shift'])
        hold_macro = None
        if mod == 'Super':
            if not all(picker_bound(m, sym, 'mapped-prev' if 'Shift' in m else 'mapped-next')
                       and picker_bound(m, 'XF86Launch7', 'commit') for m in variants):
                continue
            hold_macro = SUPER_HOLD
        elif all(picker_bound(m, sym, 'mapped-windows-prev' if 'Shift' in m else 'mapped-windows')
                 and picker_bound(m, 'XF86Launch6', 'windows-commit') for m in variants):
            key, hold_macro = ALT_MAPPED, ALT_HOLD
        elif not all(k in policy and k in live and
                     live[k][0] == policy[k][0] == policy[primary][0]
                     for k in [(frozenset(m), sym) for m in ([], [mod])]):
            continue
        else:
            # Only remove our own single-key macro when restoring legacy Alt+Tab.
            preset[:] = [r for r in preset if not (r.get('output_symbol') == ALT_HOLD and
                         [k.get('code') for k in r['input_combination']] == [56])]
        combo = [{'type': 1, 'code': c, 'origin_hash': origin} for c in (code, 15)]
        expected = dict(input_combination=combo, mapping_type='key_macro',
                        target_uinput='keyboard', output_symbol=key,
                        release_combination_keys=False)
        found = [p for p in preset if len(p['input_combination']) == 2 and
                 {(x.get('type'), x.get('code')) for x in p['input_combination']}
                 == {(1, code), (1, 15)}]
        if len(found) > 1:
            raise ValueError('窗口切换组合键重复，保留原配置')
        if found:
            found[0].update(expected)
        else:
            preset.append(expected)
        if hold_macro:
            single = [p for p in preset if len(p['input_combination']) == 1 and
                      p['input_combination'][0].get('type') == 1 and
                      p['input_combination'][0].get('code') == code]
            if len(single) > 1 or (single and single[0].get('output_symbol') != hold_macro):
                raise ValueError(f'左 {mod} 已有其他映射，保留现有预设')
            hold = dict(expected, input_combination=combo[:1], output_symbol=hold_macro)
            if single:
                single[0].update(hold)
            else:
                preset.append(hold)


def changes(home):
    before = {p: read(home / p) for p in (CONFIG, PRESET, FCITX)}
    config = json.loads(before[CONFIG]) if before[CONFIG] is not None else {'version': '2.2.1'}
    preset = json.loads(before[PRESET]) if before[PRESET] is not None else []
    if not isinstance(config, dict) or not isinstance(config.setdefault('autoload', {}), dict):
        raise ValueError('无法识别自动加载配置')
    if not isinstance(preset, list) or not all(isinstance(x, dict) for x in preset):
        raise ValueError('无法识别键盘预设')
    matches = [p for p in preset if is_caps(p)]
    if len(matches) > 1:
        raise ValueError('多个 Caps 映射冲突，保留现有预设')
    if not matches:
        preset.append({'input_combination': [{'type': 1, 'code': 58, 'origin_hash': ORIGIN}]})
    rule = matches[0] if matches else preset[-1]
    if not rule['input_combination'][0].get('origin_hash'):
        rule['input_combination'][0]['origin_hash'] = ORIGIN
    rule.update(mapping_type='key_macro', target_uinput='keyboard', output_symbol=MACRO)
    window_keys(home, preset, rule['input_combination'][0]['origin_hash'])
    config['autoload'][DEVICE] = NAME
    result = {}
    for rel, obj in ((PRESET, preset), (CONFIG, config)):
        if before[rel] is None or json.loads(before[rel]) != obj:
            result[rel] = (before[rel], json.dumps(obj, ensure_ascii=False, indent=4).encode())
    fixed = trigger(before[FCITX])
    if fixed != before[FCITX]:
        result[FCITX] = (before[FCITX], fixed)
    return result


def query(*cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        return p.stdout.strip() if not p.returncode else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def state():
    out = query(*BUS, 'get_state', 's', DEVICE)
    return out.removeprefix('s ').strip('"')


def active_session():
    session = query('loginctl', 'show-user', str(os.getuid()), '-p', 'Display', '--value')
    if not session:
        return False
    props = query('loginctl', 'show-session', session, '-p', 'Desktop', '-p', 'Active').splitlines()
    return 'Active=yes' in props and 'Desktop=COSMIC' in props


def check(home):
    try:
        status = '待修复' if changes(home) or (home / RELOAD).exists() else '已启用' if state() == 'RUNNING' else '待检查'
    except (OSError, ValueError):
        status = '配置异常'
    return ('Caps 短按 / 长按', status, '已启用')


def maintain(home):
    if not active_session():
        return '等待活动的 COSMIC 桌面会话'
    edits = changes(home)
    pending = home / RELOAD
    if PRESET in edits or CONFIG in edits:
        put(pending, b'1')
    for rel, (old, new) in edits.items():
        target = home / rel
        if old is not None:
            put(home / BACKUP / rel, old)
        if read(target) != old:
            raise ValueError('配置正在编辑，稍后重试')
        put(target, new)
        print('已恢复', rel.name)
    if FCITX in edits and subprocess.run(['fcitx5-remote', '--check'], timeout=4).returncode == 0:
        subprocess.run(['fcitx5-remote', '-r'], check=True, timeout=5)
    current = state()
    if current == 'STARTING':
        for _ in range(12):
            time.sleep(.2)
            current = state()
            if current != 'STARTING':
                break
        if current == 'STARTING':
            return '键盘映射启动中'
    if current == 'RUNNING' and not pending.exists():
        return 'Caps-WowType 配置匹配，键盘映射运行中'
    if not current:
        raise ValueError('无法查询 input-remapper 服务，未重置键盘')
    # The CLI enumerates /dev/input as the current user. The running daemon
    # already knows the keyboard, so no input group membership is necessary.
    subprocess.run([*BUS, 'set_config_dir', 's', str(home / BASE)],
                   capture_output=True, check=True, timeout=5)
    p = subprocess.run([*BUS, 'start_injecting', 'ss', DEVICE, NAME],
                       capture_output=True, text=True, timeout=15)
    if not p.returncode and p.stdout.strip() == 'b true':
        for _ in range(20):
            time.sleep(.15)
            if state() == 'RUNNING':
                pending.unlink(missing_ok=True)
                return '已恢复内置键盘 Caps-WowType 映射'
    raise ValueError('内置键盘映射未启动，请检查 input-remapper 服务日志')
