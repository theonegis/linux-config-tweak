"""Caps and window switching on attached USB and Bluetooth keyboards. No input event access."""
from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import Path
import time

from . import caps
from .engine import put

STATE = Path('.local/state/desktop-appearance-manager/keyboards')
PRESETS = caps.BASE / 'presets'
CODES = {1:'key', 2:'rel', 3:'abs', 4:'msc', 5:'sw', 17:'led', 18:'snd', 21:'ff'}
LEFT_ALT, CAPS_LOCK = 56, 58
SUPERS = {125:'KEY_LEFTMETA', 126:'KEY_RIGHTMETA'}


def bits(text):
    # sysfs prints a sequence of native unsigned longs, high word first.
    mask = int(''.join(word.zfill(16) for word in text.split()), 16)
    return [i for i in range(mask.bit_length()) if mask & (1 << i)]


def device(path):
    d = path / 'device'
    def read(name):
        return (d/name).read_text().rstrip('\n')
    name, phys = read('name'), read('phys')
    bus = int(read('id/bustype'), 16)
    if (bus not in (3, 5) or not name or name == caps.DEVICE or
            name.lower().startswith('input-remapper') or phys.startswith('input-remapper') or
            'yubikey' in name.lower() or not name.isprintable() or name.startswith('-')):
        return None
    # Some Bluetooth HID drivers expose a virtual bus with a Bluetooth address.
    bluetooth = bus == 5 and re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', phys)
    if '/virtual/input/' in str(path.resolve()) and not (bluetooth or (bus == 3 and phys.startswith('usb-'))):
        return None
    events = bits(read('capabilities/ev'))
    if not {1, 2, 3}.intersection(events):
        return None
    # evdev represents the event mask at index 0. Match input-remapper's
    # get_device_hash without opening the keyboard or reading its events.
    capabilities = {0:events}
    for code, file in CODES.items():
        if code in events:
            values = bits(read('capabilities/'+file))
            if values:
                capabilities[code] = values
    keys = set(capabilities.get(1, []))
    if keys == {212}:  # camera
        return None
    group = (bus, read('id/vendor'), read('id/product'), read('uniq'), phys.split('/')[0])
    origin = hashlib.md5((str(capabilities)+name).encode(), usedforsecurity=False).hexdigest()
    return group, name, keys, origin


@dataclass(frozen=True)
class Keyboard:
    key: str
    name: str
    origin: str
    supers: tuple
    node: str
    extras: tuple = ()


def discover(root=Path('/sys/class/input')):
    # Mirror input-remapper's group and duplicate-name ordering, including
    # media interfaces that share the same physical keyboard.
    groups = {}
    for path in sorted(root.glob('event*')):
        try:
            item = device(path)
        except (OSError, ValueError):
            continue  # unplug during enumeration
        if item:
            group, name, keys, origin = item
            groups.setdefault(group, []).append((name, keys, origin, str(path.resolve())))
    used = set()
    for devices in groups.values():
        name = min((d[0] for d in devices), key=len)
        key = name
        i = 2
        while key in used:
            key = f'{name} {i}'
            i += 1
        used.add(key)
        for _, keys, origin, node in devices:
            supers = tuple(sorted(keys.intersection(SUPERS)))
            extras = tuple(sorted(keys.intersection({LEFT_ALT, CAPS_LOCK})))
            if {15, 30, 44, 57}.issubset(keys) and (supers or extras):
                yield Keyboard(key, name, origin, supers, node, extras)
                break


def component(name):
    if not isinstance(name, str) or not name or name in ('.', '..') or not name.isprintable():
        raise ValueError('预设名称无效')
    return ''.join('_' if c in '/\\?%*:|"<>' else c for c in name)


def rules(board, original, *, explicit_alt=False):
    if not isinstance(original, list):
        raise ValueError('无法识别原预设')
    result = []
    for rule in original:
        if not isinstance(rule, dict):
            raise ValueError('无法识别原映射')
        single_caps = caps.is_caps(rule)
        keys = {v.get('code') for v in rule['input_combination'] if v.get('type') == 1}
        if keys.intersection(board.supers) or keys == {15}:
            raise ValueError('已有 Super 或 Tab 映射，保留原预设')
        # Replace only the two requested bindings in our generated copy.
        if CAPS_LOCK in board.extras and single_caps:
            continue
        if LEFT_ALT in board.extras and keys == {LEFT_ALT, 15} and len(rule['input_combination']) == 2:
            continue
        if (CAPS_LOCK in board.extras and CAPS_LOCK in keys) or (
                LEFT_ALT in board.extras and keys == {LEFT_ALT}):
            raise ValueError('Caps 组合键或单独的左 Alt 已有映射，保留原预设')
        result.append(rule)

    def add(codes, macro):
        item = dict(input_combination=[
            dict(type=1, code=c, origin_hash=board.origin) for c in codes],
            target_uinput='keyboard', mapping_type='key_macro', output_symbol=macro)
        if codes != (CAPS_LOCK,):
            item['release_combination_keys'] = False
        result.append(item)

    if CAPS_LOCK in board.extras:
        add((CAPS_LOCK,), caps.MACRO)
    if LEFT_ALT in board.extras:
        if explicit_alt:
            var = 'damalt' + ident(board)
            add((LEFT_ALT, 15), caps.ALT_MAPPED.replace('damalt', var))
            add((LEFT_ALT,), caps.ALT_HOLD.replace('damalt', var))
        else:
            add((LEFT_ALT, 15), caps.ALT_TAB)
    for code in board.supers:
        # The macro variable store is shared with other keyboards.
        var = 'dam' + ident(board) + '_' + str(code)
        hold = caps.SUPER_HOLD.replace('KEY_LEFTMETA', SUPERS[code])
        for codes, macro in (((code, 15), caps.SUPER_TAB), ((code,), hold)):
            add(codes, macro.replace('dampicker', var))
    return result


def ident(board):
    return hashlib.sha256(board.key.encode()).hexdigest()[:16]


def state(board):
    return caps.query(*caps.BUS, 'get_state', 's', board.key).removeprefix('s ').strip('"')


def plan(home, board, config, routes=None):
    directory = home / PRESETS / component(board.name)
    if any(d.is_symlink() for d in (home/caps.BASE, home/PRESETS, directory)):
        raise ValueError('拒绝修改链接目录')
    preset = 'DAM-SuperTab-' + ident(board)
    path = directory / (preset + '.json')
    source = config.get(board.key)
    original = []
    if source:
        if component(source) != source or source == preset:
            raise ValueError('原预设名称冲突，保留原配置')
        raw = caps.read(directory/(source+'.json'))
        if raw is None:
            raise ValueError('原自动加载预设缺失')
        original = json.loads(raw)
    if routes is None:
        routes = []
        caps.window_keys(home, routes, board.origin)
    explicit_alt = any(r['output_symbol'] == caps.ALT_HOLD for r in routes)
    data = json.dumps(rules(board, original, explicit_alt=explicit_alt),
                      ensure_ascii=False, indent=4).encode()
    return preset, path, data


def signature(home, board, owner, data):
    stamp = home / STATE / (ident(board)+'.json')
    version = json.dumps([owner, board.node, hashlib.sha256(data).hexdigest()]).encode()
    return stamp, version


def apply(home, board, config, owner, routes=None):
    preset, path, data = plan(home, board, config, routes)
    stamp, version = signature(home, board, owner, data)
    last, old = caps.read(stamp), caps.read(path)
    current = state(board)
    if not current or current == 'STARTING':
        raise ValueError('映射服务暂不可用或启动中')
    if current == 'RUNNING' and last == version and old == data:
        return
    if current == 'RUNNING' and not last and not config.get(board.key):
        raise ValueError('已有手动启用的预设，保留原配置')
    if old and not last and old != data:
        raise ValueError('同名预设已存在，保留原配置')
    if old and old != data:
        put(home/STATE/(preset+'.previous'), old)
    put(path, data)
    put(stamp, b'pending')
    caps.query(*caps.BUS, 'set_config_dir', 's', str(home/caps.BASE))
    if caps.query(*caps.BUS, 'start_injecting', 'ss', board.key, preset) == 'b true':
        for _ in range(16):
            time.sleep(.15)
            if state(board) == 'RUNNING':
                put(stamp, version)
                print(board.key, '已启用', ', '.join(features([board])))
                return
    raise ValueError('加载失败，将自动重试')


def config_for(home):
    config = json.loads((home/caps.CONFIG).read_bytes())
    if not isinstance(config, dict) or not isinstance(config.get('autoload', {}), dict):
        raise ValueError('无法识别 input-remapper 配置')
    return config.get('autoload', {})


def owner_id():
    owner = caps.query('busctl', '--system', 'call', 'org.freedesktop.DBus',
        '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'GetNameOwner', 's', 'inputremapper.Control')
    return (Path('/proc/sys/kernel/random/boot_id').read_text().strip()+owner) if owner else ''


def features(boards):
    if any(CAPS_LOCK in b.extras for b in boards):
        yield 'Caps'
    if any(LEFT_ALT in b.extras for b in boards):
        yield 'Alt+Tab'
    if any(b.supers for b in boards):
        yield 'Super+Tab'


def maintain(home):
    if not caps.active_session():
        return '等待活动的 COSMIC 会话'
    boards = list(discover())
    if not boards:
        return '等待 USB 或蓝牙键盘接入'
    # Reuse the built-in keyboard's route validation without changing its preset.
    routes = []
    caps.window_keys(home, routes, boards[0].origin)
    outputs = {r['output_symbol'] for r in routes}
    wanted = set(features(boards))
    if 'Caps' in wanted:
        fcitx = caps.read(home / caps.FCITX)
        if caps.trigger(fcitx) != fcitx:
            raise ValueError('等待 Fcitx 的 Ctrl+Space 触发键就绪')
    if 'Alt+Tab' in wanted and not outputs.intersection({caps.ALT_TAB, caps.ALT_MAPPED}):
        raise ValueError('等待 Alt+Tab 窗口切换快捷键就绪')
    if 'Super+Tab' in wanted and caps.SUPER_HOLD not in outputs:
        raise ValueError('等待 Super+Tab 确认快捷键就绪')
    config, owner = config_for(home), owner_id()
    if not owner:
        raise ValueError('等待 input-remapper 服务')
    failed = []
    for board in boards:
        try:
            apply(home, board, config, owner, routes)
        except (OSError, ValueError) as e:
            failed.append(f'{board.key} · {e}')
    if failed:
        raise ValueError('，'.join(failed))
    return f'外接键盘映射已核对 {len(boards)} 台'


def check(home):
    boards = list(discover())
    label = '外接键盘映射'
    if not boards:
        return label, '未连接', '未连接'
    ready = 0
    owner = owner_id()
    routes = []
    try:
        caps.window_keys(home, routes, boards[0].origin)
        config = config_for(home)
    except (OSError, ValueError):
        return label, '配置待检查', f'{len(boards)}/{len(boards)}'
    for board in boards:
        try:
            _, path, data = plan(home, board, config, routes)
            stamp, version = signature(home, board, owner, data)
            if caps.read(path) == data and caps.read(stamp) == version and state(board) == 'RUNNING':
                ready += 1
        except (OSError, ValueError):
            pass
    return label, f'{ready}/{len(boards)}', f'{len(boards)}/{len(boards)}'
