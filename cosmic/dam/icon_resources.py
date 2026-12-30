"""Fill holes only. The Colloid maintainer owns aliases and cache refresh."""
import subprocess


def restore(home):
    for name in ('Colloid','Colloid-Light','Colloid-Dark'):
        saved = home/'.local/state/desktop-appearance-manager/resources'/name
        dest = home/'.local/share/icons'/name
        if not (saved/'index.theme').is_file():
            raise ValueError('缺少本地图标快照 '+name)
        if dest.is_symlink() or not dest.parent.resolve().is_relative_to(home.resolve()):
            raise ValueError('图标目录异常 '+name)
        result = subprocess.run(['rsync','-rlt','--ignore-existing','--omit-dir-times',
                                 '--itemize-changes',str(saved)+'/',str(dest)+'/'],
                                stdout=subprocess.PIPE,check=True)
        if result.stdout.strip():
            yield dest


def upgrade(home, source):
    """Preserve the extra themes shipped in older on-device maintainers."""
    import hashlib
    from .engine import put
    dest = home/'.local/lib/cosmic-colloid-icons/maintain'
    if not dest.is_file() or dest.is_symlink():
        return
    data = dest.read_bytes()
    if hashlib.sha256(data).hexdigest() not in {
        'f39d2e6469ee85aef258acc2deecf14262cd602597e02b80b4a8c8f8a8feabcc',
        '7a9c4ec76261e6dd7940f9d5f77eeaa43880afdd7744eb78cde503f13cb022dc',
    }:
        return
    start = source.index(b'# DAM resource restore')
    end = source.index(b'def snapshot',start)
    put(dest,data.replace(b'def snapshot',source[start:end]+b'def snapshot',1),dest.stat().st_mode & 0o777)


if __name__ == '__main__':
    from pathlib import Path
    upgrade(Path.home(),Path('maintenance/scripts/cosmic-colloid-icons/maintain').read_bytes())
