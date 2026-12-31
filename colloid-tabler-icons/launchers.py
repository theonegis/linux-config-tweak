"""Optional, reversible Icon= changes to user launchers only."""
import hashlib
import json
from pathlib import Path
import re
import tempfile


def with_icon(text, icon):
    """Keep comments, translations, line endings and action sections intact."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.strip() == '[Desktop Entry]'), None)
    if start is None:
        raise ValueError('缺少 Desktop Entry')
    newline = '\r\n' if lines[start].endswith('\r\n') else '\n'
    end = start + 1
    while end < len(lines) and not lines[end].lstrip().startswith('['):
        if re.match(r'^\s*Icon\s*=', lines[end]):
            lines[end] = f'Icon={icon}' + newline
            break
        end += 1
    else:
        lines[start] = '[Desktop Entry]' + newline
        lines.insert(start+1, f'Icon={icon}' + newline)
    return ''.join(lines)


def write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        candidate = Path(tmp)/'new'
        candidate.write_bytes(text.encode())
        candidate.chmod(mode)
        candidate.replace(path)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def bind(folder, state, filename, source, icon):
    path = folder/filename
    record = state/(filename+'.json')
    if record.exists():
        return
    if path.is_symlink() or (path.exists() and source != path):
        raise ValueError(f'保留冲突的用户启动项 {path}')
    original = source.read_bytes().decode()
    changed = with_icon(original, icon)
    if original == changed:
        return
    previous = original if path.exists() else None
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    write(record, json.dumps(dict(previous=previous, sha=digest(changed))))
    write(path, changed, mode)
    print(filename, '→', icon)


def unbind(folder, state):
    conflicts = []
    for record in sorted(state.glob('*.desktop.json')):
        path = folder/record.stem
        info = json.loads(record.read_text())
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes().decode()) != info['sha']:
            conflicts.append(path.name)
            continue
        if info['previous'] is None:
            path.unlink()
        else:
            write(path, info['previous'], path.stat().st_mode & 0o777)
        record.unlink()
        print('已恢复', path.name)
    if conflicts:
        raise ValueError('以下启动项已变化，原样保留，请手工核对 ' + ', '.join(conflicts))
