import argparse
import os
import sys
import subprocess
from pathlib import Path
from . import policy, audit
from .engine import Manager
from . import system

def main():
    p=argparse.ArgumentParser(description='Desktop Appearance Manager · COSMIC 桌面外观管理器')
    handlers={'maintain-keyboards':system.keyboards, 'maintain-caps':system.caps,
              'maintain-shortcuts':system.shortcuts}
    sub=p.add_subparsers(dest='action')
    for action in ('status','apps','tasks','scan','watch','maintain-dwt',*handlers,'backup','events','tui'):
        sub.add_parser(action)
    sub.add_parser('dispatch').add_argument('group')
    sub.add_parser('finish-policy').add_argument('key')
    sub.add_parser('seed-events')
    sub.add_parser('pending-report')
    sub.add_parser('schedule-packages')
    sub.add_parser('hub').add_argument('params',nargs='+')
    sub.add_parser('patches')
    for action in ('inventory','snapshot','snapshots','report','archive'):
        sub.add_parser(action)
    sub.add_parser('visual').add_argument('--baseline',action='store_true')
    restore=sub.add_parser('restore')
    restore.add_argument('id')
    scope=restore.add_mutually_exclusive_group()
    scope.add_argument('--config-only',action='store_true')
    scope.add_argument('--triggers',action='store_true')
    restore.add_argument('--apply',action='store_true')
    sub.add_parser('maintain-performance')
    sub.add_parser('inspect-performance')
    sub.add_parser('batch').add_argument('group')
    for action in ('run','logs','enable','disable'):
        sub.add_parser(action).add_argument('key',choices=list(system.TASKS))
    for action in ('apply','undo','ignore','resume'):
        sp=sub.add_parser(action)
        sp.add_argument('key')
        if action=='apply':sp.add_argument('--mode',choices=['auto','x11','wayland'],default='auto')
    sub.add_parser('maintain-policy').add_argument('key',choices=list(policy.USER))
    for action in ('audit','fix'):
        sub.add_parser(action).add_argument('key',choices=list(policy.P2))
    args=p.parse_args()
    a=args.action or ('tui' if sys.stdin.isatty() and sys.stdout.isatty() else 'status')
    if a=='hub':
        from . import hub
        hub.main(args.params)
        return
    if a in ('inventory','snapshot','snapshots','restore'):
        from . import recovery
        recovery.run(a,args)
        return
    if a in ('report','archive','visual'):
        from . import health
        if a=='visual':
            script=health.AUTO/'visual.py'
            if not script.is_file():
                raise ValueError('未安装视觉测试套件')
            try:
                subprocess.run(['/usr/bin/python3','-B',script]+(['--baseline'] if args.baseline else []),
                               check=True)
            finally:
                print(health.report())
            return
        print(health.report(periodic=a=='archive'))
        return
    if a in ('dispatch','seed-events','pending-report','finish-policy'):
        from . import dispatch
        if a=='dispatch':dispatch.dispatch(args.group)
        elif a=='finish-policy':dispatch.finish_policy(args.key,os.environ.get('SERVICE_RESULT','unknown'))
        elif a=='seed-events':dispatch.seed()
        else:dispatch.pending_report()
        return
    if a=='schedule-packages':
        from . import packages
        packages.schedule()
        return
    if a=='patches':
        script=Path.home()/'.local/lib/cosmic-auto-build/maintain.py'
        if not script.is_file():
            raise ValueError('请先安装 COSMIC 自动维护')
        subprocess.run(['/usr/bin/python3','-B',script,'--status'],check=True)
        from . import native
        for name,result in native.summary(Path.home()).items():
            print(name,result)
        from . import bennu
        info = bennu.Task(Path.home()).component()
        if info:
            if info['native']:
                print('Bennu', info['version'], '官方版已通过 .hidden 检测，补丁暂停，使用系统版')
            else:
                patched = info['valid'] and not info['flags']
                print('Bennu',info['version'],'下次启动使用 .hidden 补丁' if patched else '下次启动使用系统版')
        from . import fcitx_modules
        for key in fcitx_modules.ADDONS:
            addon = fcitx_modules.Task(Path.home(), key).component()
            if addon:
                print(addon['target'], addon['version'], '下次启动使用补丁' if addon['valid'] else '下次启动使用系统版')
        return
    if a in ('maintain-performance','inspect-performance','batch'):
        from . import performance
        if a=='batch':
            from . import dispatch
            dispatch.dispatch(args.group, periodic=True)
        elif a=='maintain-performance':performance.maintain()
        else:performance.inspect()
        return
    if a=='watch' and 'COSMIC' not in os.environ.get('XDG_CURRENT_DESKTOP','').upper().split(':'):
        return
    if a=='maintain-policy':
        policy.maintain(args.key)
        return
    if a=='audit':
        audit.report(args.key, Path.home()/'.local/state/desktop-appearance-manager/alerts')
        return
    if a=='fix':
        issues=audit.inspect(args.key)
        if not issues:
            print('巡检正常，无需修复')
        elif not sys.stdin.isatty():
            raise ValueError('仅允许在交互终端确认修复')
        elif input('、'.join(issues)+'。'+audit.confirm_text(args.key)+'？[y/N] ').lower()=='y':
            print(audit.repair(args.key))
        else:
            print('已取消')
        return
    if a in handlers:
        print(handlers[a].maintain(Path.home()))
        return
    if a=='maintain-dwt':
        from .touchpad import maintain
        print('已恢复打字防误触' if maintain(Path.home()) else '打字防误触已开启')
        return
    m=Manager()
    if a=='tui':
        from .ui import open_ui
        open_ui(m)
    elif a in ('watch','scan'):print(m.scan())
    elif a=='status':
        for name,current,target in system.check(m):print('✓' if current==target else '!',name,current,'  目标',target)
        print(f"已登记 {len(m.data['known'])} 个应用，管理 {len(m.data['owned'])} 个覆盖，待确认 {len(m.data['pending'])} 个")
    elif a=='apps':
        for key,row in m.discover().items():
            print(key,row['family'],m.label(key),row['reason'],sep='\t')
    elif a=='tasks':
        for key,value in system.status().items():print(key,system.TASKS[key][0],value,sep='\t')
    elif a=='events':print('\n'.join(m.data['events'][-30:]))
    elif a=='backup':print(system.backup(m))
    elif a in ('apply','undo','ignore','resume'):
        m.change(args.key,args.mode if a=='apply' else a)
        print(args.key,'已更新')
    else:print(system.control(a,args.key))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:sys.exit(str(e))
