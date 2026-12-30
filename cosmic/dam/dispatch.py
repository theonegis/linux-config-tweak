"""On-demand, trailing-edge dispatch. No polling process between events."""
import hashlib
import json
import os
from pathlib import Path
import time

from . import packages, performance, health
from .engine import put
from .shared import stamp


def metadata(path):
    try:
        link = stamp(path.lstat())
        return (link, stamp(path.stat())) if path.is_symlink() else link
    except FileNotFoundError:
        return None


def fingerprint(unit):
    watched = {}
    for line in (performance.UNITS/unit).read_text().splitlines():
        if not line.startswith('PathChanged='):
            continue
        path = Path(line.partition('=')[2].replace('%h', str(Path.home())))
        # In-place edits leave directory timestamps unchanged.
        if path.is_dir() and path.name == 'applications':
            # Ignore cache/index churn. Do not skip edits with an unchanged count.
            for child in path.glob('*.desktop'):
                watched[str(child)] = metadata(child)
        else:
            watched[str(path)] = metadata(path)
    return hashlib.sha256(json.dumps(watched,sort_keys=True).encode()).hexdigest()


def inputs(group):
    if group == 'scan':
        return {'scan':fingerprint('dam-scan.path')}
    return {k:fingerprint('dam-policy@'+k+'.path') for k in performance.BATCH[group]}


def remember(key, value):
    put(health.STATE/'events'/key, value.encode())


def seed():
    for group in (*performance.BATCH, 'scan'):
        for k,v in inputs(group).items():
            if not (health.STATE/'events'/k).exists():
                remember(k,v)


def enabled(group):
    paths = {'dam-scan.path':'scan'} if group == 'scan' else {
        'dam-policy@'+k+'.path':k for k in performance.BATCH[group]}
    output = performance.ctl('list-units','--state=active','--plain',
                             '--no-legend','--no-pager',*paths)
    return {paths[line.split()[0]] for line in output.splitlines()
            if line.split() and line.split()[0] in paths}


def installing():
    # Observe dpkg/apt advisory locks without ever acquiring a system lock.
    try:
        locks = {line.split()[5] for line in Path('/proc/locks').read_text().splitlines()
                 if len(line.split()) >= 6}
        for name in ('lock','lock-frontend'):
            st = (packages.STATUS.parent/name).stat()
            if f'{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}' in locks:
                return True
    except OSError:
        pass
    return False


def dispatch(group):
    if group in ('scan','catchup'):
        with health.locked('scan-events.lock'):
            _dispatch('scan', catchup=group=='catchup')
        return
    if group not in performance.BATCH:
        raise ValueError('未知策略组')
    _dispatch(group)


def _dispatch(group, catchup=False):
    scan = group == 'scan'
    completed = health.STATE/'events/last-scan'
    while True:
        current = inputs(group)
        changed = set()
        for k,v in current.items():
            saved = health.STATE/'events'/k
            if not saved.is_file() or saved.read_text() != v:
                changed.add(k)
        if catchup:
            # The login timer can land directly after a directory event.
            if not completed.exists() or not 0 <= time.time()-completed.stat().st_mtime < 120:
                changed.add('scan')
        if not changed:
            return
        status = packages.generation() if scan else None
        time.sleep(4 if scan else 2)
        if scan and (status != packages.generation() or installing()):
            continue
        if current != inputs(group):
            continue
        selected = changed if catchup else changed & enabled(group)
        if not selected:
            return
        if scan:
            # The service owns the icon extension too. Wait for its final result.
            performance.ctl('start','dam-scan.service')
        else:
            with health.locked('batch-'+group+'.lock'):
                performance.run_batch(group, selected)
        for key in selected:
            remember(key,current[key])
        if scan:
            completed.touch()
        # Repeat for changes during a scan or repair, including in-place edits.
        if current == inputs(group):
            return


def pending_report():
    files = [health.STATE/'report.pending',health.STATE/'archive.pending']
    while True:
        before = [metadata(p) for p in files]
        time.sleep(4)
        if before == [metadata(p) for p in files]:
            break
    # Consume before checking. PathExists will re-arm if another build ends
    # during the check, including a failure or a periodic archive request.
    periodic = False
    for p in files:
        try:
            p.unlink()
            periodic |= p == files[1]
        except FileNotFoundError:
            pass
    try:
        print(health.report(periodic=periodic))
    except Exception:
        files[int(periodic)].touch()
        raise


def finish_policy(key, result):
    # The half-hour timer also checks unchanged binaries. Keep the final result
    # of each rebuild, all failures, and the first successful recovery.
    if key not in ('terminal','picker'):
        raise ValueError('未知构建任务')
    root = health.STATE
    lib = Path.home()/'.local/lib'
    binary = (lib/'cosmic-term-overlay/cosmic-term' if key=='terminal'
              else lib/'desktop-appearance-manager/window-picker')
    files = (root/'packages'/key, root/(key+'-version'),root/'native'/(key+'.json'), binary)
    signature = json.dumps([result,*map(metadata,files)]).encode()
    last = root/'events'/('result-'+key)
    if result != 'success' or not last.is_file() or last.read_bytes()!=signature:
        (root/'report.pending').touch()
        put(last,signature)
