"""Manage COSMIC Panel entries, keeping unrelated slots and the Dock intact."""
import configparser
import json
import re
import subprocess
import time
from pathlib import Path

from .engine import SAFE, parse, put

CARDS = {
    'weather': ('天气', '共享顶栏城市与预报缓存', 'weather-clear-symbolic'),
    'calendar': ('月历', '按月浏览，快速返回今天', 'x-office-calendar-symbolic'),
    'monitor': ('系统监控', 'CPU 与内存使用率', 'utilities-system-monitor-symbolic'),
    'status': ('设备状态', '电池、音量、麦克风与实时网速', 'audio-volume-high-symbolic'),
}
ZONES = ('左侧', '中间', '右侧')
TAB = 'local.Tabler.Topbar'
ORDER = (
    ['local.cosmic.AppControl', TAB+'Workspaces', TAB+'AppLibrary', 'local.cosmic.WorkspaceDots'],
    ['com.system76.CosmicAppletTime', TAB+'Weather', 'local.cosmic.Privacy'],
    [TAB+k for k in ('StatusHub','Tiling','Audio','Bluetooth','Network','Battery','Notifications','Power')],
)
NAMES = dict(zip(sum(ORDER, []), (
    '应用管理','工作区总览','应用程序','工作区指示器','日期与时间','天气','隐私指示器',
    '状态中心','窗口平铺','声音','蓝牙','网络','电池','通知','电源'), strict=True))
# Parse only COSMIC's lists of literal desktop IDs. Refuse unfamiliar RON.
_LIST = r'\[\s*(?:"[\w.+@-]+"\s*(?:,\s*"[\w.+@-]+"\s*)*,?\s*)?\]'
FORM = (rf'\s*Some\s*\(\s*\(\s*({_LIST})\s*,\s*({_LIST})\s*,?\s*\)\s*\)\s*',
        rf'\s*Some\s*\(\s*({_LIST})\s*\)\s*')


def cards(home):
    path=home/'.config/cosmic-desktop-widgets/visible.json'
    saved=json.loads(path.read_bytes()) if path.exists() else []
    if not isinstance(saved,list) or not all(isinstance(x,bool) for x in saved):
        raise ValueError('无法读取桌面组件配置')
    return dict(zip(CARDS,saved+[True]*len(CARDS)))


def card(home,key,on):
    if key not in CARDS:
        raise ValueError('未知卡片')
    if cards(home)[key]==on:
        return
    subprocess.run([home/'.local/bin/cosmic-desktop-widgets','--add' if on else '--remove',key],
                   check=True,timeout=15)
    for _ in range(40):
        if cards(home)[key]==on:
            return
        time.sleep(.05)
    raise ValueError('桌面组件没有确认更改，请检查服务状态')


def applets(home):
    result={}
    for folder in [Path('/usr/share/applications'),Path('/usr/local/share/applications'),
                   home/'.local/share/applications']:
        for file in folder.glob('*.desktop'):
            key=file.stem
            if not SAFE.fullmatch(key):
                continue
            result.pop(key,None)
            try:
                if file.stat().st_size>524288:
                    continue
                text=file.read_text()
                if 'X-CosmicApplet' not in text:
                    continue
                entry=parse(text)
                if (entry.get('X-CosmicApplet')=='true' and entry.get('Hidden')!='true'
                        and entry.get('Type')=='Application' and entry.get('Exec')):
                    result[key]=NAMES.get(key) or entry.get('Name[zh_CN]') or entry.get('Name',key)
            except (OSError,UnicodeError,KeyError,ValueError,configparser.Error):
                continue
    return result


class Panel:
    def __init__(self,home):
        self.home=home
        root=home/'.config/cosmic/com.system76.CosmicPanel.Panel/v1'
        self.paths=[root/'plugins_wings',root/'plugins_center']
        self.raw=[p.read_text() for p in self.paths]
        self.slots=[]
        parsed=[]
        for i,raw in enumerate(self.raw):
            text=('Some([])' if i else 'Some(([], []))') if raw.strip()=='None' else raw
            match=re.fullmatch(FORM[i],text)
            if not match:
                raise ValueError('顶栏格式无法安全识别，已保留原配置')
            parsed.append((text,match))
        for i,n in ((0,1),(1,1),(0,2)):
            text,m=parsed[i]
            self.slots.append((i,text,m.span(n),re.findall(r'"([^"]+)"',m[n])))
        self.zones=[x[-1] for x in self.slots]

    def edit(self,key,zone):
        if not SAFE.fullmatch(key) or zone not in (-1,0,1,2):
            raise ValueError('无效的顶栏操作')
        current=[z for z,items in enumerate(self.zones) for item in items if item==key]
        if len(current)>1:
            raise ValueError('存在重复组件，请先在系统面板设置中确认')
        if zone==-1:
            if not current:
                return
            z=current[0]
            self.zones[z].remove(key)
        else:
            if current:
                if current==[zone]:
                    return
                raise ValueError('组件已在其他位置加载，请刷新')
            if key not in applets(self.home):
                raise ValueError('组件未安装或已停用')
            z=zone
            items=self.zones[z]
            order=ORDER[z]
            pos=len(items)
            if key in order:
                n=order.index(key)
                before=next((v for v in reversed(order[:n]) if v in items),None)
                pos=items.index(before)+1 if before else next(
                    (i for i,v in enumerate(items) if v in order[n+1:]),len(items))
                if key=='local.cosmic.AppControl':
                    pos=0
            items.insert(pos,key)
        i,text,(start,end),items=self.slots[z]
        new=text[:start]+json.dumps(items,ensure_ascii=False)+text[end:]
        path=self.paths[i]
        if (path.is_symlink() or not path.parent.resolve().is_relative_to(self.home.resolve())
                or any(p.read_text()!=old for p,old in zip(self.paths,self.raw))):
            raise ValueError('顶栏配置已变动，请刷新后重试')
        put(path,new.encode(),path.stat().st_mode & 0o777)
        if path.read_text()!=new:
            raise ValueError('面板设置有变化，请刷新核对')
