"""Discover desktop entries as data. Never execute an application to identify it."""
import configparser
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parents[1]
SPECIAL = {
    "wechat": "微信 · 数字及 Emoji，原生 Wayland",
    "qq": "QQ · 独立字体，原生 Wayland",
    "wemeetapp": "腾讯会议 · 优先使用原生 Wayland",
    "aurora-pdf": "Aurora PDF · GPUI 缩放",
    "chatgpt": "ChatGPT · 原生 Wayland",
    "dev.warp.Warp": "Warp · 动态圆角",
    "com.system76.CosmicTerm": "COSMIC Terminal · Wayland 与输入法",
    "com.system76.CosmicAppletNetwork": "Wi-Fi · 信号强度",
    "local.cosmic.Appearance": "外观管理器",
}
SAFE = re.compile(r'[A-Za-z0-9_+.-]+')
FAMILIES = ('GTK', 'Qt', 'Electron')
MODES = ('auto', 'x11', 'wayland')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def put(file, data, mode=0o600):
    if file.is_symlink():
        raise ValueError(f'不改写符号链接 {file}')
    if file.is_file() and file.read_bytes() == data:
        return False
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=file.parent) as tmp:
        new = Path(tmp)/'stage'
        new.write_bytes(data)
        new.chmod(mode)
        new.replace(file)
    return True


def parse(text):
    doc = configparser.ConfigParser(interpolation=None, strict=False, delimiters=('=',))
    doc.optionxform = str
    doc.read_string(text)
    return dict(doc['Desktop Entry'])


def command(line):
    words = shlex.split(line)
    while words and (words[0] in ('env', '/usr/bin/env', '-u') or '=' in words[0]):
        if words[0] == '-u':
            words.pop(0)
        if words:
            words.pop(0)
    return words[0] if words else ''


def framework(key, entry):
    line = entry.get('Exec', '')
    exe = command(line)
    name = Path(exe).name
    if entry.get('X-Flatpak') or name == 'flatpak':
        return 'Flatpak'
    if key in SPECIAL or key.startswith(('com.system76.', 'local.Colloid.')):
        return '专用' if key in SPECIAL else 'COSMIC'
    if name.startswith(('electron', 'chromium', 'google-chrome')) or '--ozone-platform' in line:
        return 'Electron'
    if 'QT_QPA_PLATFORM=' in line:
        return 'Qt'
    if 'GDK_BACKEND=' in line:
        return 'GTK'
    path = Path(shutil.which(exe) or exe)
    if not path.is_absolute() or not path.is_file():
        return '未知'
    # Look at local ELF metadata only. No ldd, shell or app launch.
    path = path.resolve()
    if path.parent == Path('/usr/bin') and path.stat().st_size < 4096:
        # Resolve only a trivial package-owned shell forwarder, without evaluation.
        forward = re.fullmatch(rb'#!/bin/sh\s+exec (/usr/lib/[A-Za-z0-9./_+-]+) "\$@"\s*', path.read_bytes())
        if forward:
            path = Path(os.fsdecode(forward[1]))
            if not path.is_file():
                return '未知'
    if (path.parent/'resources/app.asar').is_file() or (path.parent/'resources/electron.asar').is_file():
        return 'Electron'
    with path.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            return '未知'
        data = stream.read(1024*1024)
        if b'GPUI_X11_SCALE_FACTOR' in data or (path.stat().st_size>1024*1024 and
                b'GPUI_X11_SCALE_FACTOR' in stream.read(16*1024*1024)):
            return 'GPUI'
    if re.search(rb'libQt[56](Core|Gui|Widgets)\.so', data):
        return 'Qt'
    if b'libgtk-' in data or b'libgtk-x11' in data:
        return 'GTK'
    return '未知'


def fonts(a):
    def alias(name, *values):
        tags = ''.join(f'<family>{escape(x)}</family>' for x in dict.fromkeys(values))
        return f'  <alias binding="strong"><family>{name}</family><prefer>{tags}</prefer></alias>'
    return ('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
            '<fontconfig>\n  <include>/etc/fonts/fonts.conf</include>\n' +
            '\n'.join([alias('sans-serif', a['latin'], a['han']),
                       alias('system-ui', a['latin'], a['han']), alias('monospace', a['mono'])])
            + '\n</fontconfig>\n').encode()


class Manager:
    def __init__(self, home=None, sources=None):
        self.home = home or Path.home()
        self.cfg = self.home/'.config/desktop-appearance-manager'
        self.state = self.home/'.local/state/desktop-appearance-manager'
        self.apps = self.home/'.local/share/applications'
        self.db = self.state/'inventory.json'
        self.sources = sources if sources is not None else [
            self.home/'.local/share/flatpak/exports/share/applications',
            Path('/var/lib/flatpak/exports/share/applications'),
            Path('/usr/local/share/applications'), Path('/usr/share/applications'),
            Path('/var/lib/snapd/desktop/applications')]
        self.profile = tomllib.loads(((self.cfg/'profile.toml') if (self.cfg/'profile.toml').exists()
                                      else BASE/'profile.toml').read_text())
        self.a = self.profile['appearance']
        if not SAFE.fullmatch(self.a['cursor']) or not SAFE.fullmatch(self.a['icons']):
            raise ValueError('图标或光标主题名无效')
        for name in ('cursor_size', 'x11_size'):
            if not isinstance(self.a[name], int) or not 8 <= self.a[name] <= 192:
                raise ValueError('光标尺寸无效')
        self.entries = {}
        self.events = []
        self.reload()

    def reload(self):
        self.data = json.loads(self.db.read_text()) if self.db.exists() else {
            'known': [], 'owned': {}, 'skip': [], 'pending': [], 'events': [], 'initialized': False}

    @contextmanager
    def locked(self):
        self.state.mkdir(parents=True, exist_ok=True)
        with (self.state/'lock').open('a') as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.reload()
            self.events = []
            yield

    def save(self):
        self.data['events'] = (self.data['events'] + self.events)[-250:]
        self.events = []
        put(self.db, json.dumps(self.data, ensure_ascii=False, indent=2).encode())

    def record(self, text):
        self.events.append(time.strftime('%m-%d %H:%M  ') + text)

    def target(self, key):
        if not SAFE.fullmatch(key) or key.startswith('.'):
            raise ValueError('无效的应用 ID')
        return self.apps/(key+'.desktop')

    def discover(self):
        self.entries = {}
        files = {}
        for folder in [*self.sources, self.apps]:
            for p in sorted(folder.glob('*.desktop')):
                key = p.stem
                if SAFE.fullmatch(key) and not key.startswith('.'):
                    files.setdefault(key, []).append(p)
        for key, group in files.items():
            own = self.data['owned'].get(key)
            user = self.target(key)
            local = user in group
            p = user if local else group[0]
            if own and not own['local']:
                p = next((f for f in group if str(f)==own['source']), None)
                if p is None:
                    continue
            try:
                if not p.is_file() or p.stat().st_size>524288:
                    continue
                text = p.read_text()
                if own and own['local']:
                    text = (self.state/own['backup']).read_text()
                d = parse(text)
                if d.get('Type')!='Application' or any(d.get(k,'').lower()=='true' for k in
                        ('Hidden','NoDisplay','X-CosmicApplet')) or not d.get('Exec'):
                    continue
                family = framework(key, d)
                desc = d.get('Name[zh_CN]') or d.get('Name[zh]') or d.get('Name',key)
                reason = ''
                if key in SPECIAL or family=='COSMIC':
                    reason = SPECIAL.get(key,'COSMIC 原生主题')
                elif family=='Flatpak':
                    reason = 'Flatpak 沙箱 · 使用共享字体与主题'
                elif d.get('DBusActivatable','').lower()=='true':
                    reason = 'D-Bus 激活，保留原启动方式'
                elif d.get('Terminal','').lower()=='true' or 'Settings' in d.get('Categories','').split(';'):
                    reason = '终端命令或系统工具'
                elif p.is_symlink() or (local and len(group)>1 and not own):
                    reason = '已有个人覆盖或链接'
                elif re.search(r'GPUI_X11_SCALE_FACTOR=|FONTCONFIG_FILE=|XCURSOR_(THEME|SIZE)=|QT_QPA_PLATFORM=|GDK_BACKEND=|--ozone-platform', d['Exec']):
                    reason = '已有专用参数'
                elif key in self.profile['automation']['exclude']:
                    reason = '配置已排除'
                if own and user.exists() and digest(user.read_bytes())!=own['hash']:
                    reason = '发现手动修改，已保护'
                self.entries[key] = dict(name=desc, family=family, source=p, local=p==user,
                                         fields=d, text=text, reason=reason)
            except (OSError, UnicodeError, ValueError, configparser.Error, KeyError, RuntimeError):
                continue
        return self.entries

    def describe(self,key):
        a=self.entries[key]
        fields=a['fields']
        lines=['应用   '+a['name'], 'ID     '+key, '框架   '+a['family'],
               '状态   '+self.label(key), '来源   '+str(a['source']),
               '图标   '+fields.get('Icon','未指定'), '']
        if a['reason']:
            lines += [a['reason']]
        else:
            mode=self.data['owned'].get(key,{}).get('mode','auto')
            out=parse(self.render(key,mode).decode())
            lines+=['当前策略   '+mode, '匹配图标   '+out.get('Icon','未指定'),
                    '启动参数预览（不执行）']
            # Keep argument strings inside the TUI, never save them in the event log.
            import textwrap
            lines+=textwrap.wrap(out['Exec'],width=52)
        return lines

    def label(self, key):
        app = self.entries[key]
        if key in self.data['owned']:
            return '已保护' if app['reason'] else '已适配'
        if key in self.data['skip']:
            return '已忽略'
        if app['family']=='Flatpak':
            return '共享配置'
        if app['reason']:
            return '专用规则' if key in SPECIAL else '保留原样'
        return '待确认' if key in self.data['pending'] else '系统默认'

    def render(self, key, mode):
        app = self.entries[key]
        if app['reason']:
            raise ValueError(app['reason'])
        if mode not in MODES:
            raise ValueError('未知模式')
        a = self.a
        size = a['x11_size' if mode=='x11' else 'cursor_size']
        font = str(self.cfg/'fonts.conf')
        if not re.fullmatch(r'[/A-Za-z0-9_.+-]+',font):
            raise ValueError('配置路径含特殊字符，无法安全生成启动项')
        args = [f'FONTCONFIG_FILE={font}', 'XCURSOR_THEME='+a['cursor'],f'XCURSOR_SIZE={size}']
        family = app['family']
        if family=='GPUI':
            args.append(f"GPUI_X11_SCALE_FACTOR={a['x11_size']/a['cursor_size']:g}")
        if mode!='auto':
            if family=='GTK':
                args.append('GDK_BACKEND='+mode)
            elif family=='Qt':
                args.append('QT_QPA_PLATFORM='+('xcb' if mode=='x11' else mode))
            elif family!='Electron':
                raise ValueError('仅已识别的 GTK、Qt、Electron 可选择后端')
        old = app['fields']['Exec']
        if family=='Electron' and mode!='auto':
            if command(old)!=old.split()[0]:
                raise ValueError('复杂启动命令不能安全插入 Electron 参数')
            old = old.replace(command(old),command(old)+' --ozone-platform='+mode,1)
        result = '/usr/bin/env '+' '.join(args)+' '+old
        text = app['text']
        head, tail = text.split('[Desktop Entry]',1)
        main, sep, rest = tail.partition('\n[')
        main,n = re.subn(r'(?m)^Exec=.*$',lambda m:'Exec='+result,main)
        if n!=1:
            raise ValueError('启动项格式不支持')
        icon = app['fields'].get('Icon','')
        candidates = [Path(icon).stem if icon.startswith('/') else icon,key,Path(command(old)).name]
        for candidate in candidates:
            if not SAFE.fullmatch(candidate) or candidate in ('.','..'):
                continue
            if any((root/a['icons']/'apps/scalable'/(candidate+'.svg')).is_file()
                   for root in [self.home/'.local/share/icons',Path('/usr/share/icons')]):
                main = re.sub(r'(?m)^Icon=.*$',lambda m:'Icon='+candidate,main,count=1)
                break
        return (head+'[Desktop Entry]'+main+sep+rest).encode()

    def apply(self, key, mode):
        app = self.entries[key]
        blob = self.render(key,mode)
        p = self.target(key)
        prev = self.data['owned'].get(key)
        if prev and (p.is_symlink() or p.exists() and digest(p.read_bytes())!=prev['hash']):
            raise ValueError('已被外部修改')
        if not prev and not app['local'] and p.exists():
            raise ValueError('个人启动项刚刚变更')
        if not prev and app['local'] and p.read_bytes()!=app['text'].encode():
            raise ValueError('启动项刚刚变更')
        if not prev and app['local']:
            backup = 'backup/'+digest(app['text'].encode())+'.desktop'
            put(self.state/backup,p.read_bytes())
        else:
            backup = prev['backup'] if prev else ''
        if shutil.which('desktop-file-validate'):
            with tempfile.TemporaryDirectory() as d:
                check = Path(d)/(key+'.desktop')
                check.write_bytes(blob)
                if subprocess.run(['desktop-file-validate',check],capture_output=True).returncode:
                    raise ValueError('启动项校验失败')
        perm = stat.S_IMODE(p.stat().st_mode)&0o777 if p.exists() else 0o644
        changed = put(p,blob,perm)
        self.data['owned'][key] = dict(source=str(app['source']),local=app['local'],
                                       hash=digest(blob),mode=mode,backup=backup,perm=perm)
        if changed:
            self.record('应用适配  '+key+'  '+mode)

    def undo(self,key):
        item = self.data['owned'][key]
        p = self.target(key)
        if p.is_symlink() or (p.exists() and digest(p.read_bytes())!=item['hash']):
            raise ValueError('已有外部修改，保留文件')
        if item['local']:
            if p.exists():
                put(p,(self.state/item['backup']).read_bytes(),item['perm'])
        else:
            p.unlink(missing_ok=True)
        del self.data['owned'][key]
        self.record('撤销适配  '+key)

    def change(self,key,mode):
        with self.locked():
            self.discover()
            if key not in self.entries:
                raise ValueError('找不到应用')
            if mode=='undo':
                if key not in self.data['owned']:
                    raise ValueError('此应用没有管理器创建的覆盖')
                self.undo(key)
            elif mode not in ('ignore','resume'):
                put(self.cfg/'fonts.conf',fonts(self.a))
                self.apply(key,mode)
            elif mode=='ignore' and key in self.data['owned']:
                self.undo(key)
            flag = set(self.data['skip'])
            if mode in ('ignore','undo'):
                flag.add(key)
            else:
                flag.discard(key)
            if mode == 'resume' and key in self.data['skip']:
                self.data['known'] = [k for k in self.data['known'] if k != key]
            self.data['skip']=sorted(flag)
            self.data['pending']=[k for k in self.data['pending'] if k!=key]
            self.save()

    def scan(self):
        with self.locked():
            self.discover()
            init = not self.data['initialized']
            add = set() if init else set(self.entries)-set(self.data['known'])
            pending = set(self.data['pending']) & self.entries.keys()
            owned = self.data['owned']
            put(self.cfg/'fonts.conf',fonts(self.a))
            for k in sorted(set(owned)-self.entries.keys()):
                orig = Path(owned[k]['source'])
                if (not orig.exists() and orig.parent.is_dir()) or (orig.is_file() and not owned[k]['local']):
                    try:
                        self.undo(k)
                    except ValueError as e:
                        self.record(f'{k}  {e}')
            for k in sorted(set(owned) | add | pending):
                if k not in self.entries or k in self.data['skip']:
                    continue
                a = self.entries[k]
                if k in add:
                    self.record(f"发现  {k}  {a['family']}  {a['reason']}")
                if a['reason']:
                    if a['reason']=='发现手动修改，已保护':
                        pending.add(k)
                    else:
                        pending.discard(k)
                    continue
                if k not in owned and (a['family'] not in (*FAMILIES,'GPUI') or a['family'] not in self.profile['automation']['frameworks']):
                    pending.add(k)
                    continue
                try:
                    self.apply(k,owned.get(k,{}).get('mode','auto'))
                    pending.discard(k)
                except (ValueError,OSError) as e:
                    self.record(f'跳过  {k}  {e}')
                    pending.add(k)
            if init:
                self.record(f'已登记现有应用  {len(self.entries)} 个，保留原配置')
            self.data.update(known=sorted(self.entries),initialized=True,pending=sorted(pending))
            self.save()
            return f'应用 {len(self.entries)}   新增 {len(add)}   已适配 {len(owned)}   待确认 {len(pending)}'
