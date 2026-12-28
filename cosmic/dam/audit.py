"""Report drift separately from interactive, explicitly confirmed repair."""
import os
import pwd
import re
import subprocess as sp
import time
from pathlib import Path
from .engine import put
from .policy import DATA, P2, run, template

EFI=Path('/sys/firmware/efi/efivars')
SOURCE=Path('/etc/apt/sources.list.d/system.sources')
MODULES={'zsh-autocomplete':'marlonrichert/zsh-autocomplete',
         'zsh-autosuggestions':'zsh-users/zsh-autosuggestions'}


def shell(home):
    issues=[]
    if pwd.getpwuid(os.getuid()).pw_shell!='/usr/bin/zsh':
        issues.append('账户登录 Shell')
    def text(p):
        return p.read_text() if p.is_file() else ''
    zsh=text(home/'.zshrc')
    if not re.search(r'(?m)^\s*(?:source|\.)\s+[^\n]*zim.*?/init\.zsh',zsh,re.I):
        issues.append('Zimfw 加载')
    for name in ('zimfw.zsh','init.zsh'):
        if not text(home/'.zim'/name):
            issues.append(name)
    zim=text(home/'.zimrc')
    for name,repo in MODULES.items():
        if (not re.search(r'(?m)^\s*zmodule\s+'+re.escape(repo)+r'(?:\s|$)',zim)
                or not (home/'.zim/modules'/name/(name+'.plugin.zsh')).is_file()):
            issues.append(name)
    return issues


def boot(root=EFI):
    issues=[]
    for name,want in [('LoaderEntryDefault','pop_os-current.conf'),('LoaderConfigTimeout','0')]:
        path=root/(name+'-4a67b082-0a4c-41cf-b6c7-440b29bb8c4f')
        if not path.exists() or path.read_bytes()[4:].decode('utf-16le').rstrip('\0').lower()!=want:
            issues.append('默认 Pop!_OS' if 'Entry' in name else '隐藏启动菜单')
    return issues


def mirrors(path=SOURCE):
    if not path.is_file():
        return ['缺少 Ubuntu 源']
    def fields(text):
        return {k.lower():v.strip() for k,v in re.findall(r'(?m)^([\w-]+):[ \t]*(.*)$', text)}
    actual=fields(path.read_text())
    expected=fields((DATA/'system.sources').read_text())
    return [k for k in ('enabled','types','uris','suites','components','signed-by')
            if actual.get(k)!=expected.get(k)]


def inspect(key):
    try:
        return {'boot':boot,'mirrors':mirrors,'shell':lambda: shell(Path.home())}[key]()
    except (OSError, ValueError):
        return ['无法读取配置']


def report(key, store):
    faults=inspect(key)
    print(P2[key][0], '、'.join(faults) if faults else '正常')
    marker=store/('alert-'+key)
    if not faults:
        marker.unlink(missing_ok=True)
        return
    message='、'.join(faults)
    if marker.is_file() and marker.read_text()==message and time.time()-marker.stat().st_mtime<86400:
        return
    run('busctl','--user','call','org.freedesktop.Notifications',
        '/org/freedesktop/Notifications','org.freedesktop.Notifications','Notify','susssasa{sv}i',
        'Desktop Appearance Manager','0','preferences-system','设置异常 · '+P2[key][0],
        message+'。运行 dam fix '+key+' 查看并确认修复。','0','0','12000')
    put(marker,message.encode())
    os.utime(marker,None)


def confirm_text(key):
    return {'boot':'将默认启动项设为 Pop!_OS 并隐藏启动菜单',
            'shell':'恢复 Zsh 登录 Shell、Zimfw 和两个补全插件',
            'mirrors':'恢复阿里云 Ubuntu 源及该文件的发行版与签名设置'}[key]


def repair(key):
    """Only called after the explicit CLI or TUI confirmation."""
    issues=inspect(key)
    if not issues:
        return '巡检正常，无需修复'
    if '无法读取配置' in issues:
        raise ValueError('无法核验配置，已取消')
    if key=='shell':
        h=Path.home()
        store=h/'.local/state/desktop-appearance-manager'
        saved=store/'resources/zim'
        if not (saved/'init.zsh').exists():
            raise ValueError('缺少 Zimfw 本地备份')
        run('rsync','-rl','--ignore-existing',str(saved)+'/',str(h/'.zim')+'/')
        for name in ['zimfw.zsh','init.zsh']:
            if name in issues:
                put(h/'.zim'/name,(saved/name).read_bytes())
        for name in MODULES:
            if name in issues:
                part=Path('modules')/name/(name+'.plugin.zsh')
                put(h/'.zim'/part,(saved/part).read_bytes())
        for file in ['.zimrc','.zshrc']:
            path=h/file
            old=path.read_text() if path.exists() else ''
            new=old
            if file=='.zimrc':
                for repo in MODULES.values():
                    if not re.search(r'(?m)^\s*zmodule\s+'+re.escape(repo)+r'(?:\s|$)',new):
                        new+='\nzmodule '+repo+'\n'
            elif 'Zimfw 加载' in issues:
                new+='\nZIM_HOME=$HOME/.zim\nsource "$ZIM_HOME/init.zsh"\n'
            if new!=old:
                put(store/'backup'/('before-fix'+file),old.encode())
                put(path,new.encode())
        if '账户登录 Shell' in issues:
            run('pkexec','/usr/sbin/usermod','-s','/usr/bin/zsh',pwd.getpwuid(os.getuid()).pw_name)
    else:
        run('pkexec','/usr/bin/python3','-I','/usr/local/lib/desktop-appearance-manager/manual.py',key)
    left=inspect(key)
    return '仍需处理 '+','.join(left) if left else '已修复并复查'
