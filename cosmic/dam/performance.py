"""Coordinate background work without changing application or theme settings."""
from pathlib import Path
import os
import re
import sqlite3
import subprocess
import time

from .engine import put

HOME = Path.home()
UNITS = HOME/'.config/systemd/user'
LOCK = Path('/usr/local/lib/desktop-appearance-manager/build.lock')
ROOT_POLICY = Path('/etc/systemd/system/dam-greeter-us.service.d/70-dam-performance.conf')
BUILD = {
    'dam-policy@terminal': '%h/.local/bin/dam maintain-policy terminal',
    'dam-policy@picker': '%h/.local/bin/dam maintain-policy picker',
    'cosmic-local-build@wifi': '%h/.local/lib/cosmic-local-build/build wifi',
    'cosmic-local-build@drag': '%h/.local/lib/cosmic-local-build/build drag',
    'cosmic-local-build@tabler': '/usr/bin/python3 -B %h/.local/lib/cosmic-tabler-icons/maintenance/maintain.py',
    **{'cosmic-local-build@'+k: '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py '+k for k in ('comp','files')},
    **{'desktop-repair@'+k: '%h/.local/lib/desktop-repair/maintain '+k for k in ('warp','wechat','history','notifications')},
    'cosmic-local-build@panel': '/usr/bin/python3 -B %h/.local/lib/cosmic-auto-build/maintain.py panel',
    'cosmic-local-build@bennu': '/usr/bin/python3 -B -m dam.bennu',
}
# One process per periodic batch. Each policy retains its own path and manual service.
BATCH = {
    'session': ('session','fcitx','cursor'),
    'theme': ('fonts','theme'),
    'apps': ('app-profiles','flatpak'),
}
TIMER = {
    'dam-keyboards': (15,'15min'), 'dam-dwt': (30,'30min'),
    'dam-shortcuts': (40,'30min'), 'dam-caps': (50,'5min'),
    'dam-scan': (115,'30min'),
    **{'dam-audit@'+k:(310+20*i,'6h') for i,k in enumerate(('boot','shell','mirrors'))},
    **{k:(125+i*15,'30min' if k.startswith('dam-policy') else '6h') for i,k in enumerate(BUILD)},
}

def ctl(*args):
    return subprocess.run(['systemctl','--user',*args],capture_output=True,text=True,
                          timeout=35,check=True).stdout

def run_batch(group):
    from . import policy
    keys=BATCH[group]
    timers=['dam-policy@'+key+'.timer' for key in keys]
    active=set(line.split()[0] for line in ctl('list-units','--state=active','--plain',
               '--no-legend','--no-pager',*timers).splitlines() if line.split())
    errors=[]
    for key,timer in zip(keys,timers):
        if timer not in active:
            continue
        try:
            policy.maintain(key)
        except Exception as exc:
            print(f'{key} 核对失败 {exc}',flush=True)
            errors.append(key)
    if errors:
        raise ValueError('定时维护失败 '+', '.join(errors))

def timer(delay,period,unit=''):
    # Reset inherited time expressions, including OnUnitActiveSec.
    return ('[Timer]\nOnStartupSec=\nOnActiveSec='+str(delay)+'s\nOnUnitInactiveSec='+
            period+'\nAccuracySec=2s\nRandomizedDelaySec=0\n'+('Unit='+unit+'\n' if unit else ''))

def build_options(command,lock,cpus):
    return (f'[Service]\nExecStart=\nExecStart=/usr/bin/flock --no-fork {lock} {command}\n'
            'TimeoutStartSec=3h\nEnvironment=JOBS=3 CARGO_BUILD_JOBS=3 RAYON_NUM_THREADS=3\n'
            f'CPUAffinity={cpus}\nCPUQuota=250%\nCPUWeight=15\nNice=15\nIOSchedulingClass=idle\n')

def build_cpus():
    # Prefer three separate cores, leaving the first one for interactive work.
    cores={}
    for cpu in sorted(os.sched_getaffinity(0)):
        top=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        try:
            key=tuple((top/k).read_text().strip() for k in ('physical_package_id','core_id'))
        except OSError:
            key=cpu
        cores.setdefault(key,cpu)
    return ' '.join(map(str,list(cores.values())[-3:]))

def configs():
    lock=str(LOCK) if LOCK.is_file() else '%t/dam-build.lock'
    cpus=build_cpus()
    for key,cmd in BUILD.items():
        if key.endswith(('@comp','@files','@panel')) and not (UNITS/(key+'.service.d/auto.conf')).is_file():
            continue
        if key.endswith('@tabler') and not (UNITS/(key+'.service.d/tabler.conf')).is_file():
            continue
        yield key+'.service',build_options(cmd,lock,cpus)
    for k,(delay,period) in TIMER.items():
        yield k+'.timer',timer(delay,period)
    for n,(group,keys) in enumerate(BATCH.items()):
        for key in keys:
            yield 'dam-policy@'+key+'.timer',timer(64+17*n,'30min','dam-batch@'+group+'.service')
    for name in ['dam-policy@','dam-audit@','dam-scan','dam-keyboards','dam-caps','dam-dwt',
                 'dam-shortcuts','cosmic-colloid-icons','cosmic-wowtype-settings']:
        yield name+'.service','[Service]\nCPUWeight=30\nNice=10\nIOSchedulingClass=idle\n'

def dropin(name):
    return UNITS/(name+'.d')/'zz-dam-performance.conf'

def maintain():
    changed=[]
    for name,data in configs():
        dest=dropin(name)
        if not dest.parent.resolve().is_relative_to(UNITS.resolve()):
            raise ValueError('拒绝外部路径 '+str(dest))
        if put(dest,data.encode(),0o644):
            changed.append(name)
    if changed:
        ctl('daemon-reload')
        timers=[t for t in changed if t.endswith('.timer')]
        if timers:
            ctl('try-restart',*timers)
    print(f'后台维护调度更新 {len(changed)} 项')
    if not LOCK.is_file() or not ROOT_POLICY.is_file():
        print('登录界面编译锁缺失，需核对系统级配置')

def read(p,default='—'):
    try:return Path(p).read_text().strip()
    except OSError:return default

def output(*args):
    try:
        x=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,text=True)
        return x.stdout.strip() if not x.returncode else ''
    except (OSError,subprocess.TimeoutExpired):
        return ''

def sync_check():
    db=HOME/'.SynologyDrive/data/db/sys.sqlite'
    if not db.exists():return '未检测到同步数据库'
    try:
        with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=1) as c:
            roots=[Path(r[0]) for r in c.execute('SELECT sync_folder FROM session_table') if r[0]]
    except (OSError,sqlite3.Error):
        return '同步任务信息暂时不可读'
    patterns=('.cache','target','build','node_modules','__pycache__','.venv','.git')
    hits={k:0 for k in patterns}
    limit=time.monotonic()+4
    visited=0
    partial=False
    def failed(err):
        nonlocal partial
        partial=True
    for root in roots:
        if not root.is_absolute() or not root.resolve().is_relative_to(HOME) or root.is_symlink():
            partial=True
            continue
        for _,dirs,_ in os.walk(root,followlinks=False,onerror=failed):
            visited+=1
            if visited>20000 or time.monotonic()>limit:
                partial=True
                break
            for k in patterns:
                if k in dirs:
                    dirs.remove(k)
                    hits[k]+=1
    counts=' '.join(k+'='+str(n) for k,n in hits.items() if n)
    return f'{len(roots)} 个同步根目录，'+(counts or '未发现常见构建缓存')+('（部分扫描）' if partial else '')

def gpu():
    counters={}
    for p in Path('/proc').glob('[0-9]*/comm'):
        if read(p)!='ChatGPT':continue
        try:
            if b'--type=gpu-process' not in (p.parent/'cmdline').read_bytes():continue
            for fd in (p.parent/'fdinfo').iterdir():
                data=read(fd)
                ident=re.search(r'drm-client-id:\s*(\d+)',data)
                engine=re.search(r'drm-engine-render:\s*(\d+) ns',data)
                if ident and engine:
                    counters[p.parent.name,ident[1]]=int(engine[1])
        except OSError:continue
    return counters

def inspect():
    print('群晖同步目录检查',sync_check())
    errors=output('journalctl','-b','-k','-g',r'SEN[678]\._STA|SMBus is busy','--no-pager','-o','short-monotonic')
    stamps=[float(n) for n in re.findall(r'^\[\s*([\d.]+)\]',errors,re.M)]
    print('ACPI 与 SMBus',len(stamps),'条，开机一分钟后',sum(t>=60 for t in stamps),'条' if errors else '条（无日志或不可读）')
    temps={}
    for zone in Path('/sys/class/thermal').glob('thermal_zone*'):
        name=read(zone/'type')
        if name in ('SEN6','SEN7','SEN8','x86_pkg_temp'):
            v=read(zone/'temp')
            temps[name]=str(round(int(v)/1000,1))+'°C' if v.isdigit() else '未读到'
    print('温度',temps)
    print('前台调度',output('systemctl','is-active','com.system76.Scheduler.service') or '请检查')
    print('只读启动检测',output('systemd-analyze','time').replace('\n',' '))
    print('只读登录检测',next((s.strip() for s in output('systemd-analyze','critical-chain','cosmic-greeter.service').splitlines() if s.startswith('cosmic-greeter.')),'未获取'))
    print('只读电源检测',output('system76-power','profile').replace('\n',' '),'外接电源',read('/sys/class/power_supply/ADP1/online'))
    drivers={d.resolve().name for d in Path('/sys/class/drm').glob('card*/device/driver')}
    a=gpu()
    if a:
        time.sleep(1)
        b=gpu()
        delta=sum(max(0,b[k]-a[k]) for k in a.keys() & b.keys())
        print('只读 GPU 检测',sorted(drivers),'ChatGPT 渲染引擎一秒累计',round(delta/1e6,2),'ms')
    else:print('只读 GPU 检测',sorted(drivers),'未获取 ChatGPT 的渲染计数')
