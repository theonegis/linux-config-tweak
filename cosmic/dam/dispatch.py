"""On-demand, trailing-edge dispatch. No polling process between events."""
import hashlib
import json
from pathlib import Path
import stat
import time

from . import packages, performance, health
from .engine import put
from .shared import stamp


def metadata(path):
    try:
        info = path.lstat()
        link = stamp(info)
        return (link, stamp(path.stat())) if stat.S_ISLNK(info.st_mode) else link
    except FileNotFoundError:
        return None


def fingerprint(unit):
    watched = {}
    for line in (performance.UNITS/unit).read_text().splitlines():
        if not line.startswith('PathChanged='):
            continue
        path = Path(line.partition('=')[2].replace('%h', str(Path.home())))
        # In-place edits leave directory timestamps unchanged.
        if path.name == 'applications' and path.is_dir():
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
    return packages.installing()


def dispatch(group, periodic=False):
    if not periodic and group in ('scan','catchup'):
        with health.locked('scan-events.lock'):
            _dispatch('scan', catchup=group=='catchup')
        return
    if group not in performance.BATCH:
        raise ValueError('未知策略组')
    # Select inputs and publish successes under the same lock as the repair.
    with health.locked('batch-'+group+'.lock'):
        _dispatch(group, periodic=periodic)


def recent(result, value):
    return (isinstance(result, dict) and result.get('value') == value
            and isinstance(result.get('time'), (int, float))
            and 0 <= time.time() - result['time'] < 120)


def _dispatch(group, catchup=False, periodic=False):
    scan = group == 'scan'
    completed = health.STATE/'events/last-scan'
    history = health.STATE/'events'/('batch-'+group)
    while True:
        try:
            current = inputs(group)
        except OSError:
            # A missing path unit must not disable the independent timer.
            if not periodic:
                raise
            return performance.run_batch(group)
        changed = set()
        for k,v in current.items():
            saved = health.STATE/'events'/k
            if not saved.is_file() or saved.read_text() != v:
                changed.add(k)
        if catchup:
            # The login timer can land directly after a directory event.
            if not completed.exists() or not 0 <= time.time()-completed.stat().st_mtime < 120:
                changed.add('scan')
        if periodic:
            timers = performance.active_timers(group)
            changed &= timers
        elif not changed:
            return
        if changed:
            status = packages.generation() if scan else None
            time.sleep(4 if scan else 2)
            if scan and (status != packages.generation() or installing()):
                continue
            after = inputs(group)
            if periodic:
                # A paused sibling must not keep an active timer waiting.
                if timers != performance.active_timers(group) or any(
                        current[k] != after[k] for k in timers):
                    continue
            elif current != after:
                continue
        if not scan:
            results = health.read(history)
        if periodic:
            selected = {k for k in timers
                        if k in changed or not recent(results.get(k), current[k])}
        else:
            selected = changed if catchup else changed & enabled(group)
        if not selected:
            return
        if scan:
            # The service owns the icon extension too. Wait for its final result.
            performance.ctl('start','dam-scan.service')
        else:
            performance.run_batch(group, selected)
            for key in selected:
                results[key] = {'value': current[key], 'time': time.time()}
            put(history, health.encode(results))
        for key in selected:
            remember(key,current[key])
        if scan:
            completed.touch()
        # Follow-up changes belong to the enabled file watchers.
        if periodic:
            return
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
