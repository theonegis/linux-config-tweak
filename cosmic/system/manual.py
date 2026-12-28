"""Interactive DAM repair only. No systemd unit calls this program."""
from pathlib import Path
import os
import sys
import subprocess
import shutil
import tempfile
import time

def run(*args):
    return subprocess.run(args,check=True,capture_output=True,text=True).stdout

def main(action):
    if action=='boot':
        if 'pop_os-current.conf' not in run('bootctl','list','--no-pager').lower():
            raise SystemExit('未找到 Pop!_OS 启动项')
        run('bootctl','set-default','pop_os-current.conf')
        run('bootctl','set-timeout','menu-hidden')
    elif action=='mirrors':
        if 'UBUNTU_CODENAME=resolute' not in Path('/etc/os-release').read_text().splitlines():
            raise SystemExit('发行版已变化，请手动检查代号')
        path=Path('/etc/apt/sources.list.d/system.sources')
        if path.is_symlink():
            raise SystemExit('拒绝修改符号链接')
        if path.exists():
            shutil.copy2(path,Path('/var/backups')/time.strftime('dam-source-%Y%m%d-%H%M%S'))
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            f.write(Path('/usr/local/lib/desktop-appearance-manager/system.sources').read_bytes())
            f.flush()
            os.fchmod(f.fileno(),0o644)
            os.replace(f.name,path)
    else:
        raise SystemExit('未知操作')

if __name__=='__main__':
    main(sys.argv[1])
