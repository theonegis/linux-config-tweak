"""COSMIC appearance, input, and session policies, run as the desktop user."""
from pathlib import Path
import ast
import hashlib
import os
import re
import shutil
import subprocess as sp
import tempfile
import tomllib
from .engine import BASE, put

DATA = BASE / 'policy'
HUB = 'io.github.marcelogomes90.cosmic-ext-applet-status-hub'
VARIANTS = ['CosmicTheme.' + v for v in ('Light','Dark','Light.Builder','Dark.Builder')]
VARIANTS += ['CosmicThemeBundle.cosmic-light.' + v for v in ('Theme','Builder')]
USER = {
    'fonts': ('字体与回退','中英文统一 OPPO Sans，等宽 Maple Mono NF CN'),
    'cursor': ('光标与手势入口','Bibata、光标尺寸及三指拖动加载脚本'),
    'theme': ('COSMIC 主题','明暗图标、原有圆角和 Colloid 资源'),
    'flatpak': ('Flatpak 外观','字体、图标及 Status Hub 兼容配置'),
    'app-profiles': ('应用专项配置','QQ、腾讯会议、ChatGPT、Aurora PDF 和 WordCraft'),
    'picker': ('旧版应用切换器','仅用于尚未安装 COSMIC Switcher 的桌面'),
    'terminal': ('COSMIC Terminal','Wayland 菜单补丁和版本适配'),
    'fcitx': ('Fcitx 基础环境','开机启动、输入法顺序、按应用记忆和输入环境'),
    'session': ('桌面与终端语言','中文界面、终端英文和关机日志重定向'),
}
P2 = {
    'shell': ('Shell 巡检','登录 Shell、Zimfw 和两个插件'),
    'boot': ('启动项巡检','Pop!_OS 默认项与隐藏菜单'),
    'mirrors': ('APT 源巡检','Ubuntu 阿里云镜像及软件源签名设置'),
}


def run(*args, **kw):
    return sp.run(args, check=True, text=True, **kw)


def out(*args):
    return run(*args, stdout=sp.PIPE).stdout.strip()


def field(text, section, key, value):
    """Edit only one INI key while retaining translations, comments and other groups."""
    if section:
        matches = list(re.finditer(r'(?m)^\['+re.escape(section)+r'\][ \t]*$', text))
        if len(matches) > 1:
            raise ValueError('重复的配置段 ' + section)
        if not matches:
            return text.rstrip() + f'\n\n[{section}]\n{key}={value}\n'
        start = matches[0].end()
        end = text.find('\n[', start)
        if end < 0:
            end = len(text)
    else:
        start, end = 0, len(text)
    part = text[start:end]
    pat = re.compile(r'(?m)^'+re.escape(key)+r'[ \t]*=.*$')
    if len(pat.findall(part)) > 1:
        raise ValueError('重复的配置项 ' + key)
    line = f'{key}={value}'
    if pat.search(part):
        part = pat.sub(lambda _: line, part)
    else:
        part = part.rstrip()+'\n'+line+('\n' if end == len(text) else '')
    return text[:start]+part+text[end:]


def set_line(text, pattern, value):
    pat = re.compile(pattern, re.M)
    if pat.search(text):
        return pat.sub(lambda _: value, text)
    return text.rstrip()+'\n'+value+'\n'


def template(name, home):
    text = (DATA/name).read_text().replace('@HOME@',str(home))
    if name in ('qq.conf','wemeet.conf') and '<!-- DAM private aliases -->' in text:
        from .app_fonts import render
        return render(Path(name).stem,text)
    return text


class Policy:
    def __init__(self, home):
        self.h = home
        self.cfg = home/'.config'
        self.cosmic = self.cfg/'cosmic'
        self.bin = home/'.local/bin'
        self.lib = home/'.local/lib'
        self.store = home/'.local/state/desktop-appearance-manager'
        self.assets = self.store/'resources'
        self.edits = []
        self.a = tomllib.loads((self.cfg/'desktop-appearance-manager/profile.toml').read_text())['appearance']

    def write(self, p, text, mode=None):
        data = text.encode() if isinstance(text,str) else text
        rel = p.relative_to(self.h)
        if p.is_symlink() or not p.parent.resolve().is_relative_to(self.h.resolve()):
            raise ValueError('不写入符号链接 '+str(rel))
        if p.exists():
            old = p.read_bytes()
            permissions = p.stat().st_mode & 0o777
            if old == data and (not mode or permissions == mode):
                return
            put(self.store/'backup/policy'/rel, old)
            if p.read_bytes() != old:
                raise ValueError('配置正在编辑 '+str(rel))
            if old == data:
                p.chmod(mode)
            else:
                put(p, data, mode or permissions)
        else:
            put(p, data, mode or 0o600)
        self.edits.append(str(rel))

    def link(self, p, target):
        if p.is_symlink() and os.readlink(p)==target:
            return
        if p.exists() and not p.is_symlink():
            if not p.is_file():
                raise ValueError('保留已有目录 '+str(p))
            put(self.store/'backup/policy'/p.relative_to(self.h), p.read_bytes())
        p.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=p.parent) as d:
            stage=Path(d)/'link'
            stage.symlink_to(target)
            stage.replace(p)
        self.edits.append(str(p.relative_to(self.h)))

    def gtk(self, key, value):
        schema='org.gnome.desktop.interface'
        if ast.literal_eval(out('gsettings','get',schema,key))!=value:
            run('gsettings','set',schema,key,str(value))
            self.edits.append('GTK '+key)

    def text(self,p,default=''):
        return p.read_text() if p.is_file() else default

    def variants(self):
        for name in VARIANTS:
            yield name, self.cosmic/('com.system76.'+name)/'v2'

    def fonts(self):
        for key, family in [('font', self.a['latin']), ('mono_font', self.a['mono'])]:
            for _,root in self.variants():
                self.write(root/key, f'(family: "{family}", weight: Normal, stretch: Normal, style: Normal,)')
            self.gtk('font-name' if key=='font' else 'monospace-font-name',family+' 10.5')
        self.write(self.cfg/'fontconfig/conf.d/50-maple-mono.conf',template('50-maple-mono.conf',self.h))
        self.link(self.cosmic/'com.system76.CosmicTk/v1/interface_font','../../com.system76.CosmicTheme.Light/v2/font')
        for name in dict.fromkeys(self.a[k] for k in ('latin','han','mono')):
            if name not in out('fc-match','-f','%{family}',name).split(','):
                raise ValueError('找不到字体 '+name)

    def cursor(self):
        a=self.a
        for _,root in self.variants():
            self.write(root/'cursor_theme', f'Some("{a["cursor"]}")')
        self.gtk('cursor-theme',a['cursor'])
        self.gtk('cursor-size',a['cursor_size'])
        self.write(self.cfg/'environment.d/86-bibata.conf',
                   f'XCURSOR_THEME={a["cursor"]}\nXCURSOR_SIZE={a["cursor_size"]}\n')
        for root in (self.h/'.icons',self.h/'.local/share/icons'):
            self.write(root/'default/index.theme','[Icon Theme]\nInherits='+a['cursor']+'\n')
        for name in ('Colloid','Colloid-Light','Colloid-Dark'):
            self.link(self.h/'.local/share/icons'/name/'cursors','/usr/share/icons/'+a['cursor']+'/cursors')
        launcher = self.bin/'cosmic-comp'
        script = template('cosmic-comp', self.h)
        # Keep the version-checked compositor installed by blur-app-shell.
        block = re.search(r'(?ms)^# BEGIN blur-app-shell\n.*?^# END blur-app-shell\n', self.text(launcher))
        if block:
            fallback = 'exec /usr/bin/cosmic-comp "$@"'
            script = script.removesuffix(fallback + '\n') + block[0] + fallback + '\n'
        self.write(launcher, script, 0o755)

    def theme(self):
        icon = self.a['icons']
        if icon != 'Colloid':
            if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._ -]*', icon) or not any(
                (d/icon/'index.theme').is_file() for d in (self.h/'.local/share/icons',Path('/usr/share/icons'))):
                raise ValueError('找不到图标主题 '+icon)
        for name,root in self.variants():
            selected = 'Colloid-Dark' if icon == 'Colloid' and 'Dark' in name else icon
            self.write(root/'icon_theme','"'+selected+'"')
            self.write(root/'corner_radii',template('corner_radii',self.h))
        self.gtk('icon-theme',icon)
        wings = self.text(self.cosmic/'com.system76.CosmicPanel.Panel/v1/plugins_wings')
        if '"local.Tabler.TopbarNetwork"' not in wings:
            self.write(self.lib/'colloid-wifi/launch',template('launch',self.h),0o755)
        # Standalone installs without our Colloid maintenance hook still recover.
        helper = self.lib/'cosmic-colloid-icons/maintain'
        if 'from dam.icon_resources import restore' not in self.text(helper):
            from .icon_resources import restore
            for dest in restore(self.h):
                run('gtk-update-icon-cache','-ft',str(dest))

    def flatpak(self):
        path=self.cfg/'flatpak-fonts/flatpak.conf'
        self.write(path,template('flatpak.conf',self.h))
        self.write(self.h/'.var/app'/HUB/'config/fontconfig/conf.d/51-inter-display-oppo.conf',
                   template('51-inter-display-oppo.conf',self.h))
        target=self.h/'.local/share/flatpak/overrides/global'
        s=self.text(target)
        context=re.search(r'(?ms)^\[Context\]\s*(.*?)(?=^\[|\Z)',s)
        fs=re.search(r'(?m)^filesystems=(.*)$',context[1]) if context else None
        items=[x for x in fs[1].split(';') if x] if fs else []
        for d in ['xdg-config/gtk-3.0','xdg-config/gtk-4.0','xdg-config/flatpak-fonts']:
            if not any(it.split(':')[0] == d for it in items):
                items.append(d+':ro')
        s=field(s,'Context','filesystems',';'.join(items)+';')
        self.write(target,field(s,'Environment','FONTCONFIG_FILE',str(path)))

    def launcher(self,name):
        path=self.h/'.local/share/applications'/(name+'.desktop')
        stock=Path('/usr/share/applications')/path.name
        base=template(path.name,self.h)
        command=re.search('(?m)^Exec=(.*)$',base)[1]
        current=self.text(path,self.text(stock,base))
        if '[Desktop Entry]' not in current:
            current=base
        self.write(path,field(current,'Desktop Entry','Exec',command))

    def app_profiles(self):
        for name,binary in [('qq','/opt/QQ/qq'),('wemeetapp','/opt/wemeet/wemeetapp.sh'),
                            ('chatgpt','/usr/bin/chatgpt'),('aurora-pdf','/usr/bin/aurora-pdf')]:
            if not Path(binary).is_file():
                print('未安装，跳过',name)
                continue
            if name in ('qq','wemeetapp'):
                kind='qq' if name=='qq' else 'wemeet'
                self.write(self.cfg/(kind+'-fonts')/'fonts.conf',template(kind+'.conf',self.h))
            if name=='chatgpt':
                self.write(self.bin/name,template(name,self.h),0o755)
            elif name=='wemeetapp':
                self.write(self.bin/'wemeet-wayland',template('wemeet-wayland',self.h),0o755)
            self.launcher(name)
        if Path('/usr/bin/wordcraft').exists():
            path=self.cfg/'wordcraft/config.toml'
            text=self.text(path)
            if tomllib.loads(text).get('displayServer')!='wayland':
                text=re.sub(r'(?m)^displayServer\s*=.*$','displayServer = "wayland"',text) if 'displayServer' in tomllib.loads(text) else 'displayServer = "wayland"\n'+text
                if tomllib.loads(text).get('displayServer')!='wayland':
                    raise ValueError('WordCraft 配置格式不兼容')
                self.write(path,text)

    def fcitx_autostart(self):
        auto=self.cfg/'autostart/org.fcitx.Fcitx5.desktop'
        content=self.text(auto,template(auto.name,self.h))
        # WPS owns the optional D-Bus override. Never copy arbitrary commands.
        wrapper=self.lib/'wps-fcitx5/fcitx5-wps'
        service=self.text(self.h/'.local/share/dbus-1/services/org.fcitx.Fcitx5.service')
        stock='/usr/bin/fcitx5'
        if all(field(content,'Desktop Entry','Exec',cmd)!=content for cmd in (stock,str(wrapper))):
            return
        use_wps=(wrapper.is_file() and os.access(wrapper,os.X_OK)
                 and 'Exec='+str(wrapper) in service.splitlines())
        content=field(content,'Desktop Entry','Exec',str(wrapper) if use_wps else stock)
        if 'Hidden=' in content:
            content=field(content,'Desktop Entry','Hidden','false')
        self.write(auto,content)

    def fcitx(self):
        self.write(self.cfg/'environment.d/85-wowtype.conf','XMODIFIERS=@im=fcitx\nQT_IM_MODULE=fcitx\n')
        self.fcitx_autostart()
        from . import caps, fcitx_config
        with fcitx_config.locked(self.h):
            profile=self.cfg/'fcitx5/profile'
            current=self.text(profile,template('profile',self.h))
            self.write(profile,fcitx_order(current))
            path=self.h/caps.FCITX
            before=caps.read(path)
            data=fcitx_config.merged(self.h,before,'fcitx')
            if caps.read(path) != before:
                raise ValueError('Fcitx 配置正在编辑，稍后重试')
            self.write(path,data)
            fcitx_config.reload_if(any(p.endswith(('fcitx5/config','fcitx5/profile')) for p in self.edits))

    def session(self):
        self.write(self.bin/'cosmic-session',template('cosmic-session',self.h),0o755)
        self.write(self.cosmic/'com.system76.CosmicSettings/v1/system_locales',
                   '[\n    "zh_CN.UTF-8",\n    "en_US.utf8",\n]')
        bus=['busctl','--system','--allow-interactive-authorization=no']
        user=['org.freedesktop.Accounts','/org/freedesktop/Accounts/User'+str(os.getuid()),'org.freedesktop.Accounts.User']
        if 'zh_CN' not in out(*bus,'get-property',*user,'Language').split(':')[0]:
            run(*bus,'call',*user,'SetLanguage','s','zh_CN.UTF-8')
            self.edits.append('账户语言')
        path=self.h/'.pam_environment'
        s=self.text(path)
        for k,v in [('LANGUAGE','zh_CN:zh:en'),('LANG','zh_CN.UTF-8')]:
            s=set_line(s,'^'+k+r'\s+DEFAULT=.*$',k+'\tDEFAULT='+v)
        self.write(path,s)
        path=self.h/'.zshrc'
        s=self.text(path)
        for key,v in [('LANG','en_US.UTF-8'),('LANGUAGE','en_US:en'),('LC_MESSAGES','en_US.UTF-8')]:
            s=set_line(s,'^export '+key+'=.*$','export '+key+'='+v)
        self.write(path,s)
        run('zsh','-n',path)


def fcitx_order(text):
    """Reorder only the first group's items and keep extra engines and groups."""
    items = list(re.finditer(r'(?ms)^\[Groups/0/Items/\d+\]\n(.*?)(?=^\[|\Z)', text))
    values={}
    for m in items:
        name=re.search(r'(?m)^Name=(.+)$',m[1])
        if not name or name[1] in values:
            raise ValueError('Fcitx 输入法分组格式异常')
        values[name[1]]=m[1]
    order=['keyboard-us','wowtype']
    if list(values)[:2]!=order:
        order += [name for name in values if name not in order]
        block=''.join(f'[Groups/0/Items/{i}]\n'+values.get(n,f'Name={n}\nLayout=\n\n').rstrip()+'\n\n'
                      for i,n in enumerate(order))
        for m in reversed(items):
            text=text[:m.start()]+text[m.end():]
        pos=items[0].start() if items else len(text)
        text=text[:pos].rstrip()+'\n\n'+block+text[pos:]
    text=field(text,'Groups/0','Default Layout','us')
    return field(text,'Groups/0','DefaultIM','wowtype')


def terminal(p):
    path=p.lib/'cosmic-term-overlay'
    binary=path/'cosmic-term'
    stamp=p.store/'terminal-version'
    version=out('dpkg-query','-W','-f='+'$'+'{source:Version}','cosmic-term')
    if not version or not Path('/usr/bin/cosmic-term').exists():
        raise ValueError('COSMIC Terminal 软件包未就绪')
    from .shared import Digest
    sha=Digest()
    key=version+' '+sha(DATA/'terminal-patch.py')+' '+sha(DATA/'terminal-build')
    from . import native, bennu_probe
    record=p.store/'native/terminal.json'
    stock=Path('/usr/bin/cosmic-term')
    key_now=native.terminal_key()
    decision=native.menu(record,native.terminal_key,lambda: bennu_probe.probe(stock,'terminal'))
    script=template('cosmic-term',p.h)
    if decision=='tested':
        script='#!/bin/sh\nexec /usr/bin/cosmic-term "$@"\n'
    else:
        terminal_overlay(p,path,binary,stamp,version,sha,key)
        # Never start a stale overlay in the interval between apt and maintenance.
        stat=out('stat','-Lc','%i:%s:%Y:%Z',str(stock))
        if not re.fullmatch(r'[0-9:]+',stat):
            raise ValueError('无法核实终端版本')
        script=script.replace('if [ -n ',f'if [ "$(stat -Lc %i:%s:%Y:%Z /usr/bin/cosmic-term)" = "{stat}" ] && [ -n ')
    if native.terminal_key()!=key_now or version!=out('dpkg-query','-W','-f='+'$'+'{source:Version}','cosmic-term'):
        raise ValueError('终端测试期间软件包已变化')
    p.write(p.bin/'cosmic-term',script,0o755)
    p.launcher('com.system76.CosmicTerm')
    p.write(p.cosmic/'com.system76.CosmicTerm/v1/font_name','"'+p.a['mono']+'"\n')
    print('终端原生菜单检查',version,decision)


def terminal_overlay(p,path,binary,stamp,version,sha,key):
    digest=sha(binary) if binary.is_file() else ''
    if (not stamp.exists() and version=='1.12.0~1797952096~26.04~d40b703' and
            digest=='fc281467a50d44586ccc3ac45db140e9ca4070c9efba5671ceadd3a708269691'):
        put(stamp,(key+' '+digest).encode())
    saved=p.assets/'cosmic-term'
    if (not digest or p.text(stamp)!=key+' '+digest) and saved.is_file() and p.text(stamp)==key+' '+sha(saved):
        p.write(binary,saved.read_bytes(),0o755)
        digest=sha(binary)
    if not digest or p.text(stamp)!=key+' '+digest or not os.access(binary,os.X_OK):
        cache=p.h/'.cache/dam-terminal'
        cache.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            run(DATA/'terminal-build',version,cwd=temp)
            new=Path(temp)/'cosmic-term'
            if not new.is_file() or version!=out('dpkg-query','-W','-f='+'$'+'{source:Version}','cosmic-term'):
                raise ValueError('构建过程中软件包已变化')
            p.write(binary,new.read_bytes(),0o755)
            p.write(path/'menu.patch',(Path(temp)/'menu.patch').read_bytes())
            put(stamp,(key+' '+sha(binary)).encode())
    if not saved.is_file() or sha(saved)!=sha(binary):
        put(saved,binary.read_bytes(),0o700)


def picker_key(version):
    return ' '.join([version]+[hashlib.sha256((DATA/name).read_bytes()).hexdigest()
                              for name in ('picker.patch','picker-build')])


def picker(p):
    if 'local.cosmic.Switcher' in p.text(p.bin/'dam-window-picker'):
        print('COSMIC Switcher 已接管快捷键，跳过旧版构建')
        return
    binary=p.lib/'desktop-appearance-manager/window-picker'
    stamp=p.store/'picker-version'
    saved=p.assets/'window-picker'
    p.write(p.bin/'dam-window-picker',(DATA/'dam-window-picker').read_bytes(),0o755)
    def version():
        return out('dpkg-query','-W','-f='+'$'+'{source:Version}','cosmic-launcher')
    current=version()
    if not current or not Path('/usr/bin/cosmic-launcher').exists():
        raise ValueError('COSMIC Launcher 软件包未就绪')
    key=picker_key(current)
    def valid(path):
        if not path.is_file() or not stamp.exists():
            return False
        with path.open('rb') as fp:
            return p.text(stamp)==key+' '+hashlib.file_digest(fp,'sha256').hexdigest()
    if not valid(binary) or not os.access(binary,os.X_OK):
        if valid(saved):
            data=saved.read_bytes()
        else:
            cache=p.h/'.cache/dam-picker'
            cache.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                run(DATA/'picker-build',current,cwd=temp)
                data=(Path(temp)/'window-picker').read_bytes()
                if current!=version() or not data.startswith(b'\x7fELF'):
                    raise ValueError('构建时 Launcher 版本或输出发生变化')
        p.write(binary,data,0o755)
        put(stamp,(key+' '+hashlib.sha256(data).hexdigest()).encode())
        run('systemctl','--user','try-restart','dam-picker.service')
    if not valid(saved):
        put(saved,binary.read_bytes(),0o700)
    print('窗口列表补丁已核对',current)


def maintain(key):
    p=Policy(Path.home())
    if key=='terminal':
        terminal(p)
    elif key=='picker':
        picker(p)
    elif key in USER:
        getattr(p,key.replace('-','_'))()
    else:
        raise ValueError('未知任务')
    print(key, '已恢复 '+', '.join(p.edits) if p.edits else '配置匹配')
