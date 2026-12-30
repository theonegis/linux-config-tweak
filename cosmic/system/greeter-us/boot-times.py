#!/usr/bin/python3
"""Compare existing boot markers without treating them as an on-screen frame."""
import json
import pwd
import re
import subprocess
import sys


def startup_markers(index):
    uid = pwd.getpwnam('cosmic-greeter').pw_uid
    # Filter in the journal. Do not collect or save general session logs.
    result = subprocess.run([
        'journalctl', '--no-pager', '-b', str(index), '-o', 'json',
        '--output-fields=MESSAGE', '--grep',
        'Startup finished in|Started cosmic-greeter.service|list dynamic UIDs|'
        'failed to read session directory|Failed to load .*fonts.*Permission denied|'
        'Failed to create watcher for com.system76.CosmicTheme.Mode',
        '_PID=1', '+', f'_UID={uid}', '+', '_SYSTEMD_UNIT=cosmic-greeter-daemon.service'
    ], capture_output=True, text=True)
    if result.returncode:
        return None
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    return [(int(row['__MONOTONIC_TIMESTAMP']) / 1_000_000, row['MESSAGE'])
            for row in rows if isinstance(row.get('MESSAGE'), str)]


def timings(rows):
    def first(key):
        return next((stamp for stamp, msg in rows if key in msg), None)
    startup = next((msg for _, msg in rows if 'Startup finished in' in msg), '')
    before = None
    if '(loader)' in startup and '(firmware)' in startup:
        units = {'min': 60, 's': 1, 'ms': .001, 'us': .000001, 'μs': .000001}
        before = sum(float(v) * units[u] for v, u in
                     re.findall(r'([0-9.]+)(min|ms|us|μs|s)', startup.split('(loader)')[0]))

    def elapsed(a, b):
        return b - a if a is not None and b is not None and b >= a else None

    def total(t):
        return before + t if before is not None and t is not None else None

    service = first('Started cosmic-greeter.service')
    users = first('list dynamic UIDs')
    sessions = first('failed to read session directory')
    theme = first('Failed to create watcher')
    return before, total(service), elapsed(users, sessions), total(theme)


if __name__ == '__main__':
    print('启动序号   固件和引导   到登录服务   用户数据阶段   到主题初始化   字体拒读次数')
    found = False
    for index in range(0, -6, -1):
        rows = startup_markers(index)
        if not rows:
            continue
        found = True
        marks = ['     --' if value is None else f'{value:7.2f}' for value in timings(rows)]
        errors = sum('Failed to load' in msg and 'Permission denied' in msg for _, msg in rows)
        print(f'{index:>6}      ' + '      '.join(marks) + f'       {errors:>4}')
    if not found:
        sys.exit('未读到可用于比较的启动记录')
    print('单位为秒。0 表示本次启动，-- 表示日志缺少该标记。')
    print('用户数据阶段为两条日志之间的间隔，已包含在主题初始化累计时间内。')
    print('主题初始化不能代替密码框首次可见的实际时间。')
