#!/usr/bin/env python3
"""Install a user icon theme. Launcher corrections are opt-in."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from xml.parsers.expat import ExpatError

import launchers
from normalize import MAX_BYTES, normalize, static_svg, vector_alpha, vector_rgba
from PIL import Image, ImageOps, ImageChops
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, Gtk

NAME = 'Colloid-Tabler'
# GTK 3 scales a symbolic PNG relative to the directory's declared Size.
MASK_SIZE = 96
SRC = Path(__file__).resolve().parent
TARGET = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share') / 'icons' / NAME
STATE = '.colloid-tabler.json'
APPS = TARGET.parent.parent/'applications'
BACKUPS = Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/NAME/'launchers'
ABSOLUTE = {'qq': 'deepin.com.qq.im', 'wechat': 'com.tencent.WeChat', 'wemeetapp': 'wemeet'}
OWN = {p.stem: p for p in (SRC/'apps').iterdir() if p.suffix in ('.svg', '.png')}
CONTEXTS = dict(actions='Actions', apps='Applications', devices='Devices',
                places='Places', status='Status')
# The desktop ID, not an unrelated replacement icon, identifies the product.
PRODUCTS = {
    'Skykeep': 'skykeep', 'input-remapper-gtk': 'input-remapper',
    'tether-gtk': 'tether', 'com.rokartur.rscode': 'rscode',
    'io.github.Gloridust.WowType.Config': 'wowtype', 'com.follow.clash': 'FlClash',
    'R': 'rlogo_icon', 'wps-office-diagnostictool': 'wps-office2023-diagnostictool',
    'nm-connection-editor': 'preferences-system-network',
}


def surface(tile, colors):
    ns = 'http://www.w3.org/2000/svg'
    top, bottom = colors.split()
    svg = ET.Element(f'{{{ns}}}svg', width='64', height='64', viewBox='0 0 64 64')
    gradient = ET.SubElement(ET.SubElement(svg, 'defs'), 'linearGradient',
                             id='surface', x2='0', y2='1')
    for pos, color in enumerate([top, bottom]):
        ET.SubElement(gradient, 'stop', {'offset': str(pos), 'stop-color': color})
    svg.append(tile)
    return svg


def artwork():
    """Compile independent SVGs from the shared tile and per-app vector marks."""
    ET.register_namespace('', 'http://www.w3.org/2000/svg')
    atlas = ET.parse(SRC/'artwork.svg')
    tile = atlas.find('./{*}defs/{*}g')
    drawings = {}
    for mark in atlas.findall('{*}symbol'):
        name = mark.attrib['id']
        if not safe(name) or name in drawings:
            raise ValueError(name)
        svg = surface(tile, mark.get('data-colors', '#f6f6f6 #efefef'))
        group = ET.SubElement(svg, 'g', {'stroke-linecap': 'round', 'stroke-linejoin': 'round'})
        group.extend(mark)
        drawings[name] = ET.tostring(svg, encoding='utf-8')
    return drawings


def safe(name):
    return bool(name and re.fullmatch(r'[A-Za-z0-9_+][A-Za-z0-9_.+-]{0,199}', name))


def lookup(name, roots=None):
    icons = Gtk.IconTheme.new()
    if roots:
        icons.set_search_path([str(p) for p in roots] + icons.get_search_path())
    icons.set_theme_name(name)
    return icons


def find(icons, name):
    if not safe(name) or not icons.has_icon(name):
        return None
    icon = icons.lookup_icon(name, [], 512, 1, Gtk.TextDirection.NONE, Gtk.IconLookupFlags(0))
    f = icon.get_file()
    if f and f.get_path():
        p = Path(f.get_path())
        if p.suffix in ('.svg', '.png') and p.is_file():
            return p
    return None


def applications():
    """Return visible app keys, preserving user desktop overrides and Flatpak IDs."""
    for app in Gio.AppInfo.get_all():
        if not app.should_show() or not hasattr(app, 'get_string') or not app.get_id():
            continue
        key = app.get_id().removesuffix('.desktop')
        yield key, app.get_string('Icon') or ''


def correction(key, current, drawings):
    if key in ABSOLUTE and current.startswith('/'):
        return ABSOLUTE[key]
    original = PRODUCTS.get(key, key)
    if original != current and (key in OWN or original in drawings):
        if not (original in drawings and safe(current) and current.startswith('unite-app-icons-')):
            return original
    return None


def bind():
    validate(TARGET)
    drawings = artwork()
    icons = lookup(NAME)
    for app in Gio.AppInfo.get_all():
        if not app.should_show() or not hasattr(app, 'get_string') or not app.get_id():
            continue
        key = app.get_id().removesuffix('.desktop')
        icon = correction(key, app.get_string('Icon') or '', drawings)
        if icon and safe(key) and find(icons, icon):
            launchers.bind(APPS, BACKUPS, key+'.desktop', Path(app.get_filename()), icon)


def plan(entries, colloid, native):
    extra = {}
    report = []
    drawings = artwork()
    for key, current in sorted(entries):
        original = PRODUCTS.get(key, key)
        suggested = correction(key, current, drawings)
        if suggested:
            status = f'启动项使用 {current or "空名称"}，建议改用 {suggested}'
        elif current in OWN:
            status = '自研'
        elif current in drawings:
            status = '手绘'
        elif original in drawings:
            extra[current] = original
            status = '手绘，兼容 Unite'
        elif not safe(current):
            status = '绝对路径或非标准名称'
        elif current.startswith('unite-app-icons-'):
            source = find(colloid, original) or find(colloid, current)
            status = 'Unite 兼容' if source else '未找到'
            if source:
                extra[current] = source
        else:
            base = find(colloid, current)
            if base and any(s in base.parts for s in ('Colloid', 'Colloid-Light', 'Colloid-Dark')):
                status = '继承 Colloid'
            else:
                source = find(native, current) or base
                status = '本机补齐' if source else '未找到'
                if source:
                    extra[current] = source
        report.append((key, status))
    return sorted(extra.items()), report


def symbolic():
    names = set()
    for row in (SRC/'symbolic.txt').read_text().splitlines():
        fields = row.partition('#')[0].split()
        if not fields:
            continue
        section, glyph, *keys = fields
        if section not in CONTEXTS or not safe(glyph) or not keys:
            raise ValueError(row)
        data = (SRC/'tabler'/f'{glyph}.svg').read_bytes()
        for name in keys:
            if name in names or not safe(name):
                raise ValueError(row)
            names.add(name)
            yield section, name, data

    # Keep GNOME's 10% steps. The small bar under a bolt shows charge level.
    frame = (SRC/'tabler/battery.svg').read_text()
    bolt = (SRC/'tabler/battery-charging.svg').read_text()
    for level in range(0, 101, 10):
        for suffix in ('', '-plugged-in', '-charged' if level == 100 else '-charging'):
            charging = suffix == '-charging'
            base = bolt if charging else frame
            bar = ''
            if level:
                y, h = (20, 2) if charging else (9, 6)
                bar = (f'<rect x="6" y="{y}" width="{level * 0.11:.2f}" height="{h}" '
                       'rx="0.7" stroke="none" fill="currentColor"/>')
            if suffix == '-plugged-in':
                bar += '<path d="M5 21h14"/>'
            if suffix == '-charged':
                bar += '<path d="M10 20l2 2 3-3"/>'
            yield 'status', f'battery-level-{level}{suffix}', base.replace('</svg>', bar+'</svg>').encode()


def paired_icons(root, symbols):
    """Reuse the same strokes and Colloid tile at app and widget sizes."""
    palette = dict(blue='#519ffc #3261db', teal='#32c3c5 #118b9f',
                   violet='#a58aef #7356ce', orange='#ffbb46 #e87520',
                   green='#47c686 #169563', red='#ff7971 #e24552')
    tile = ET.parse(SRC/'artwork.svg').find('./{*}defs/{*}g')
    for row in (SRC/'pairs.txt').read_text().splitlines():
        fields = row.partition('#')[0].split()
        if not fields:
            continue
        name, color, *aliases = fields
        mark = ET.fromstring(symbols[name])
        svg = surface(tile, palette[color])
        group = ET.SubElement(svg, 'g', transform='translate(8 8) scale(2)',
                              fill='none', stroke='white', **{'stroke-width':'2',
                              'stroke-linecap':'round', 'stroke-linejoin':'round'})
        group.extend(mark)
        for key in [name, *aliases]:
            if not safe(key):
                raise ValueError(key)
            path = root/'apps/scalable'/f'colloid-{key}-color.svg'
            path.write_bytes(ET.tostring(svg, encoding='utf-8'))
        # Legacy names do not request foreground recoloring. A narrow light
        # edge keeps the black strokes visible against a dark background.
        if aliases:
            outline = ET.Element(mark.tag, dict(mark.attrib, stroke='#161616'))
            edge = ET.SubElement(outline, 'g', stroke='white', opacity='.75',
                                 **{'stroke-width':'3.25'})
            edge.extend(mark)
            outline.extend(mark)
            for key in aliases:
                path = root/'apps/symbolic'/f'{key}.svg'
                path.write_bytes(ET.tostring(outline, encoding='utf-8'))


def color_variants(root, parent, names):
    """Keep brand silhouettes, generating only missing full-color alternatives."""
    apps = root/'apps/scalable'
    for name in sorted(names):
        if not safe(name) or name.endswith('-symbolic') or (apps/f'colloid-{name}-color.svg').exists():
            continue
        src = apps/(name+'.svg')
        if not src.exists():
            src = parent/'apps/scalable'/(name+'.svg')
        try:
            if not src.is_file() or src.stat().st_size > MAX_BYTES:
                continue
            image = vector_rgba(static_svg(src.read_bytes()))
            small = image.resize((48, 48))
            red, green, blue, alpha = small.split()
            light = ImageChops.lighter(ImageChops.lighter(red, green), blue)
            dark = ImageChops.darker(ImageChops.darker(red, green), blue)
            if sum(ImageChops.subtract(light, dark).histogram(alpha)[23:]) >= 10:
                continue
            gray = image.convert('L')
            tinted = ImageOps.colorize(gray, '#174674', '#d7f1ff', '#2e9cc1')
            tinted.putalpha(image.getchannel('A'))
            photo = io.BytesIO()
            tinted.save(photo, format='PNG')
            data = photo.getvalue()
            result = normalize(data, False) or data
        except (ValueError, OSError, ExpatError):
            continue
        (apps/f'colloid-{name}-color.png').write_bytes(result)


def inventory(root):
    result = {}
    for item in root.rglob('*'):
        if item.is_symlink() or not (item.is_dir() or item.is_file()):
            raise ValueError(f'发现额外链接或特殊文件，保留原目录 {item}')
        if item.is_file() and item != root/STATE and item != root/'icon-theme.cache':
            result[str(item.relative_to(root))] = hashlib.sha256(item.read_bytes()).hexdigest()
    return result


def validate(root, *, missing_ok=False):
    if root.is_symlink() or not root.is_dir() or not (root/STATE).is_file():
        raise ValueError(f'不是本工具安装的主题，拒绝覆盖 {root}')
    files = inventory(root)
    saved = json.loads((root/STATE).read_text())
    if missing_ok and isinstance(saved, dict) and files.items() <= saved.items():
        return files == saved
    if not files or saved != files:
        raise ValueError(f'检测到本地修改，请先检查并移走原目录 {root}')


def build(root, extra, variants=(), parent=None):
    folders = {'apps/scalable': 'Applications'}
    folders.update({f'{k}/symbolic': v for k, v in CONTEXTS.items()})
    index = ['[Icon Theme]', f'Name={NAME}', 'Comment=Colloid color apps and Tabler outlines',
             'Inherits=Colloid,Adwaita,hicolor', 'Example=aurora-dict',
             'Directories=' + ','.join(folders)]
    for folder, context in folders.items():
        (root/folder).mkdir(parents=True)
        size = 64 if folder == 'apps/scalable' else MASK_SIZE
        index.extend(['', f'[{folder}]', f'Size={size}', 'Type=Scalable',
                      'MinSize=8', 'MaxSize=512', f'Context={context}'])
    (root/'index.theme').write_text('\n'.join(index)+'\n')
    symbols = {}
    for section, name, data in symbolic():
        symbols[name] = data
        path = root/section/'symbolic'/f'{name}-symbolic.svg'
        path.write_bytes(data)
        # GTK applies a fill to every path in a symbolic SVG, including
        # Tabler's invisible bounds. Supply its native recolorable mask too.
        mask = Image.new('RGBA', (MASK_SIZE, MASK_SIZE))
        mask.putalpha(vector_alpha(data).resize(mask.size, Image.Resampling.LANCZOS))
        mask.save(path.with_suffix('.symbolic.png'))
    drawings = artwork()
    paired_icons(root, symbols)
    for name, data in drawings.items():
        (root/'apps/scalable'/f'{name}.svg').write_bytes(data)
    converted = {}
    for name, path in (dict(extra) | OWN).items():
        if isinstance(path, str) and safe(name) and path in drawings:
            (root/'apps/scalable'/f'{name}.svg').write_bytes(drawings[path])
            continue
        if not safe(name) or path.suffix not in ('.svg', '.png') or not 0 < path.stat().st_size <= 8 << 20:
            raise ValueError(f'图标名、格式或大小不符合要求 {name}')
        if path not in converted:
            data = path.read_bytes()
            proc = subprocess.run([sys.executable, '-I', '-B', SRC/'normalize.py', path.suffix[1:]],
                                  input=data, capture_output=True, timeout=10)
            if proc.returncode:
                reason = proc.stderr.decode(errors='replace').strip()[:140]
                if name in OWN:
                    raise ValueError(f'{name} 校准失败 {reason}')
                print(f'{name} 跳过，保留父主题回退 {reason}', file=sys.stderr)
                continue
            converted[path] = proc.stdout or data
        (root/'apps/scalable'/(name + path.suffix)).write_bytes(converted[path])
    shutil.copyfile(SRC/'apps/FONT-AWESOME-LICENSE.txt', root/'FONT-AWESOME-LICENSE.txt')
    for folder, notice in [('apps', 'NOTICE'), ('tabler', 'LICENSE')]:
        shutil.copyfile(SRC/folder/notice, root/f'{folder}-{notice}')
    if variants:
        color_variants(root, parent, variants)
    cache = shutil.which('gtk-update-icon-cache') or shutil.which('gtk4-update-icon-cache')
    if cache:
        subprocess.run([cache, '-q', '-f', str(root)], check=True)
    (root/STATE).write_text(json.dumps(inventory(root), sort_keys=True))


def install(target, extra, variants=(), *, repair=False):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        validate(target, missing_ok=repair)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        candidate = Path(work)/NAME
        build(candidate, extra, variants, target.parent/'Colloid')
        if repair:
            # A temporarily absent app must not lose an existing Unite alias.
            validate(target, missing_ok=True)
            for item in inventory(target):
                dest = candidate/item
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(target/item, dest)
            cache = shutil.which('gtk-update-icon-cache') or shutil.which('gtk4-update-icon-cache')
            if cache:
                subprocess.run([cache, '-q', '-f', str(candidate)], check=True)
            (candidate/STATE).write_text(json.dumps(inventory(candidate), sort_keys=True))
        validate(candidate)
        previous = Path(work)/'old'
        if target.exists() or target.is_symlink():
            validate(target, missing_ok=repair)
            target.rename(previous)
        try:
            candidate.rename(target)
        except OSError:
            if previous.exists():
                previous.rename(target)
            raise


def refresh(target, extra, variants, stamp):
    """Repair missing managed icons. Never adopt a third-party theme or edit launchers."""
    if not (target/STATE).is_file():
        print('未安装受管子主题，跳过')
        return
    complete = validate(target, missing_ok=True)
    sources = {SRC/name for name in ('artwork.svg','symbolic.txt','pairs.txt','theme.py','normalize.py')}
    sources.update(OWN.values())
    sources.update((SRC/'tabler').glob('*.svg'))
    sources.update(path for _, path in extra if isinstance(path, Path))
    parent = target.parent/'Colloid/apps/scalable'
    sources.update(parent/(name+'.svg') for name in variants if safe(name))
    def fingerprint():
        marks = []
        for path in sorted(sources):
            if path.is_file():
                st = path.stat()
                marks.append((str(path), st.st_size, st.st_mtime_ns))
        data = [sorted(variants), [(k,str(v)) for k,v in extra], marks]
        return hashlib.sha256(json.dumps(data).encode()).hexdigest()
    key = fingerprint()
    if complete and stamp.is_file() and stamp.read_text() == key:
        print('子主题完整，图标输入无变化')
        return
    install(target, extra, variants, repair=True)
    if fingerprint() != key:
        raise ValueError('图标来源已变，下次检查重试')
    stamp.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=stamp.parent, delete=False) as out:
        out.write(key.encode())
    Path(out.name).replace(stamp)
    print('已更新子主题', target)


def uninstall(target):
    validate(target)
    shutil.rmtree(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['audit', 'install', 'refresh', 'bind', 'unbind', 'uninstall'])
    action = parser.parse_args().action
    if action == 'unbind':
        launchers.unbind(APPS, BACKUPS)
        return
    if action == 'uninstall':
        if any(BACKUPS.glob('*.desktop.json')):
            raise ValueError('请先用 unbind 恢复启动项')
        uninstall(TARGET)
        print('已移除', TARGET)
        return
    parent = lookup('Colloid')
    if not any((Path(d)/'Colloid/index.theme').is_file() for d in parent.get_search_path()):
        raise ValueError('请先安装 Colloid，参见 README.md')
    if action == 'bind':
        bind()
        return
    extra, report = plan(applications(), parent, lookup('hicolor'))
    for name, status in report:
        if action == 'audit' or '建议改用' in status or status in ('未找到', '绝对路径或非标准名称'):
            print(name, status)
    count = sum(1 for _ in symbolic())
    print(f'可见启动项 {len(report)}，自研应用 {len(OWN)}，手绘 {len(artwork())}，本机补充及别名 {len(extra)}，单色图标名 {count}')
    if action in ('install','refresh'):
        variants = {a.get_string('Icon') for a in Gio.AppInfo.get_all() if hasattr(a, 'get_string')}
        if action == 'refresh':
            refresh(TARGET, extra, variants - {None}, BACKUPS.parent/'refresh.sha256')
            return
        install(TARGET, extra, variants - {None})
        print('已安装', TARGET, '，未切换当前主题。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
