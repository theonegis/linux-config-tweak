"""Local compatibility reports and conservative, non-destructive patch archival."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path

from . import packages, system
from .engine import put

HOME = Path.home()
STATE = HOME/'.local/state/desktop-appearance-manager'
AUTO = HOME/'.local/lib/cosmic-auto-build'
FLAGS = {'comp': ['disable-blur-app-shell'], 'panel': ['disable-cosmic-panel-ime'],
         'files': ['disable-cosmic-quicklook','disable-cosmic-files-window'],
         'files-applet': ['disable-cosmic-quicklook','disable-cosmic-desktop-icons']}
LABELS = {'apply':'应用', 'upstream':'上游源码已包含', 'tested':'原版对照通过',
          'off':'未启用', 'unknown':'待核验'}
EXTRA = packages.EXTRA


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).encode()


@contextmanager
def locked(name):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE/name).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def versions():
    current = packages.snapshot()
    keys = set(EXTRA).union(*packages.INPUTS.values())
    return {key:current.get(key,'未安装') for key in sorted(keys)}


def core():
    """Use the same package, source, and executable checks as the launcher."""
    spec = importlib.util.spec_from_file_location('cosmic_build', AUTO/'maintain.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    components = {}
    for key in FLAGS:
        task = module.Task(key,launch=True)
        flags = [f for f in ['cosmic-stock-core', *FLAGS[key]] if (HOME/'.config'/f).exists()]
        record = read(task.ready)
        native = task.native()
        valid = native or task.valid(full=True)
        row = dict(valid=valid, native=native, flags=flags, patches={},
                   target=task.name, package=task.package, binary=record.get('sha256') if valid else None,
                   version=record['inputs'][0] if valid else None)
        for path in task.patches:
            category, purpose = module.RULES[path.stem]
            choice = record.get('patches',{}).get(path.name) if valid else None
            row['patches'][path.name] = dict(category=category, purpose=purpose,
                decision=choice if choice in LABELS else 'unknown',
                sha256=record['inputs'][2][path.name] if valid else None)
        if key=='comp' and 'panel-blur.patch' not in row['patches']:
            category, purpose = module.RULES['panel-blur']
            row['patches']['panel-blur.patch'] = dict(category=category,purpose=purpose,decision='off')
        components[key] = row
    from . import bennu
    info = bennu.Task(HOME).component()
    if info:
        components['bennu'] = info
    from . import fcitx_modules
    for key in fcitx_modules.ADDONS:
        info = fcitx_modules.Task(HOME, key).component()
        if info:
            components[key] = info
    return components


def observe(components, previous):
    """Require evidence from all consumers across two distinct package releases."""
    grouped = {}
    for key, row in components.items():
        for name, item in row['patches'].items():
            grouped.setdefault(name, []).append((key,row,item))
    # A package event precedes the new receipt. Preserve past evidence during
    # this gap, but never archive a patch on an invalid or incomplete check.
    observations = {}
    for name, consumers in grouped.items():
        if any(not row['valid'] for _,row,_ in consumers):
            if name in previous:
                observations[name] = dict(previous[name],pending=True)
            continue
        if not all(row['valid'] and not row['flags'] and row['version']
                   and patch['category'] != '功能定制' and patch['decision'] in ('upstream','tested')
                   for key,row,patch in consumers):
            continue
        hashes = {p['sha256'] for _,_,p in consumers}
        if len(hashes)!=1 or not all(hashes):
            continue
        fingerprint = hashes.pop()
        keys = sorted(k for k,_,_ in consumers)
        old = previous.get(name,{})
        same = old.get('sha256')==fingerprint and old.get('targets')==keys
        history = list(old.get('versions',[])) if same else []
        version = [row['version'] for _,row,_ in sorted(consumers)]
        if version not in history:
            history.append(version)
        observations[name] = dict(sha256=fingerprint,targets=keys,versions=history[-2:],
                                  evidence={k:p['decision'] for k,_,p in consumers})
    return observations


def archive(evidence):
    saved = []
    for name, item in evidence.items():
        if item.get('pending') or len(item['versions']) < 2:
            continue
        source = AUTO/name
        if Path(name).name != name or source.is_symlink() or not source.is_file():
            continue
        data = source.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if sha != item['sha256']:
            continue
        folder = STATE/'archive'/Path(name).stem/sha
        if (folder/name).exists() and digest(folder/name)!=sha:
            raise ValueError('归档校验失败 '+name)
        put(folder/name,data)
        if not (folder/'evidence.json').exists():
            put(folder/'evidence.json',encode(item))
        saved.append(name)
    return saved


def visual_state(components):
    test = read(STATE/'visual/latest.json')
    if not test:
        return '尚未测试'
    if not test.get('ok'):
        return '上次未通过，请查看 '+test.get('run','')
    binaries = test.get('binaries',{})
    for key in ('comp','files-applet'):
        row = components.get(key,{})
        if not row.get('binary') or row['binary']!=binaries.get(row['target']):
            return '程序有变动，需重新测试'
    for key,path in [('cosmic-overlays','.local/lib/cosmic-search-light/cosmic-overlays'),
                     ('blur-app-shell','.local/bin/blur-app-shell'),
                     ('cosmic-switcher','.local/bin/cosmic-switcher')]:
        if not (HOME/path).is_file() or binaries.get(key)!=digest(HOME/path):
            return '浮层组件变动，需重新测试'
    return ('已建立基准' if test['baseline'] else '对照通过')+f" · {test['images']} 张 · {test['run']}"


def markdown(data):
    lines = ['# COSMIC 升级兼容性报告', '', data['time'], '',
             '视觉回归  '+data['visual'],'', '## 软件包变化','']
    for name, pair in data['changes'].items():
        lines.append(f"- {name}　{pair[0]} → {pair[1]}")
    if not data['changes']:
        lines.append('首次记录版本基线' if data['first'] else '与上次检查相比没有变化')
    if data.get('last_change') and not data['changes']:
        lines += ['', '最近一次变更　'+data['last_change']['time']]
        for key, pair in data['last_change']['changes'].items():
            lines.append(f"- {key}　{pair[0]} → {pair[1]}")
    lines += ['', '## 下次启动', '']
    if data.get('error'):
        lines.append(data['error'])
    for row in data['components'].values():
        state = ('系统版，构建记录未通过校验' if not row['valid'] else
                 '系统版，手动停用' if row['flags'] else
                 '系统版，上游已接管' if row['native'] else '定制版已就绪')
        lines.extend([f"### {row['target']}　{state}",''])
        for name,p in row['patches'].items():
            lines.append(f"- {name}　{p['category']} · {p['purpose']} · {LABELS[p['decision']]}")
        lines.append('')
    if data.get('native_checks'):
        lines += ['## 其他原生功能检查','']
        lines.extend(f'- {name}　{result}' for name,result in data['native_checks'].items())
        lines.append('')
    lines += ['## 维护与恢复','', '本次检查符合归档条件的补丁　'+('、'.join(data['eligible']) or '无'),
              '', '运行 `dam inventory` 查看文件清单，`dam snapshots` 查看恢复点。出现未就绪时先查看 `dam logs comp`、`dam logs panel` 或 `dam logs files`。','','## 维护任务','']
    for k,v in data['tasks'].items():
        lines.append(f"- {system.TASKS[k][0]}（{k}）　{v}")
    lines.extend(['','## 当前软件包',''])
    for k,v in data['packages'].items():
        lines.append(f"- {k}　{v.replace(chr(9),' · ')}")
    return ('\n'.join(lines)+'\n').encode()


def report(periodic=False):
    with locked('report.lock'):
        folder = STATE/'reports'
        previous = read(folder/'latest.json')
        current = versions()
        now = datetime.now().astimezone()
        data = dict(time=now.isoformat(timespec='seconds'),packages=current,
                    first=not previous, tasks=system.status())
        old = previous.get('packages',current)
        data['changes'] = {k:[old.get(k,'未知'),v] for k,v in current.items() if old.get(k)!=v}
        data['last_change'] = (dict(time=data['time'],changes=data['changes']) if data['changes']
                               else previous.get('last_change'))
        try:
            data['components'] = core()
        except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError) as exc:
            data['components'] = {}
            data['error'] = '无法核验自动构建记录 '+str(exc)
        from . import native
        data['native_checks'] = native.summary(HOME)
        data['visual'] = visual_state(data['components'])
        evidence = observe(data['components'], read(folder/'evidence.json'))
        put(folder/'evidence.json',encode(evidence))
        data['eligible'] = [n for n,e in evidence.items() if not e.get('pending') and len(e['versions'])>=2]
        if periodic:
            archive(evidence)
        text = markdown(data)
        # Keep upgrade events and subsequent recovery, without accumulating every timer tick.
        if not previous or data['changes'] or any(data.get(k)!=previous.get(k) for k in
                                                  ('components','native_checks','error','visual','eligible')):
            prefix = now.strftime('%Y%m%d-%H%M%S-%f')
            put(folder/(prefix+'.json'),encode(data))
            put(folder/(prefix+'.md'),text)
        put(folder/'latest.json',encode(data))
        put(folder/'latest.md',text)
        return folder/'latest.md'
