"""System appearance guard. All executable code and sources are root-owned."""
from pathlib import Path
import os
import pwd
import subprocess as sp
import tempfile
import time

BASE=Path('/usr/local/lib/desktop-appearance-manager')
STATE=Path('/var/lib/dam-appearance')
GREETER=Path('/var/lib/cosmic-greeter')
ASSETS=['fonts/MapleMono','fonts/OPPOSans','fonts/opentype/inter','icons/Bibata-Modern-Ice']
ICONS=['Colloid','Colloid-Dark','Colloid-Light']
ACCOUNT='tanzhenyu'


def save(path,data):
    blob=data.encode() if isinstance(data,str) else data
    if path.is_file() and not path.is_symlink() and path.read_bytes()==blob:
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(blob)
        f.flush()
        os.fchmod(f.fileno(),0o644)
        os.replace(f.name,path)
    print('已恢复',path,flush=True)


def sync(src,dest):
    if not src.is_dir() or dest.is_symlink():
        raise ValueError('资源路径异常 '+str(src))
    dest.mkdir(parents=True,exist_ok=True)
    sp.run(['/usr/bin/rsync','-rl','--ignore-existing','--safe-links',str(src)+'/',str(dest)+'/'],check=True)


def login_icons(theme):
    """Prepend a login-only symbolic layer. Run only after dropping privileges."""
    resources = BASE/'greeter-icons'
    symbols = sorted(resources.glob('*-symbolic.svg'))
    if not symbols:
        return
    index = theme/'index.theme'
    content = index.read_text()
    for asset in symbols:
        save(theme/'dam-login'/asset.name, asset.read_bytes())
    if '[dam-login]' in content:
        return
    if '\nDirectories=' not in content or '\n[actions/16]' not in content:
        raise ValueError('无法识别 Colloid 登录图标目录 '+str(index))
    # libcosmic searches scalable directories first for symbolic icons.
    # The first section wins when multiple directories match at a given size.
    updated = content.replace('\nDirectories=', '\nDirectories=dam-login,', 1)
    updated = updated.replace('\n[actions/16]', '''
[dam-login]
Size=16
MinSize=1
MaxSize=16
Type=Scalable
Context=Actions

[actions/16]''', 1)
    # DAM's --safe-links snapshots omit links into sibling theme directories.
    if theme.name != 'Colloid-Light' and 'Inherits=Colloid-Light,' not in updated:
        updated = updated.replace('\nInherits=', '\nInherits=Colloid-Light,', 1)
    save(theme/'index.theme.before-dam-login', content)
    save(index, updated)


def as_greeter():
    # Never write as root inside the login user's home.
    account=pwd.getpwnam('cosmic-greeter')
    if account.pw_dir!=str(GREETER):
        raise RuntimeError('登录目录已改变')
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    for variant in ('Light','Light.Builder','Dark','Dark.Builder'):
        root=GREETER/'.config/cosmic'/('com.system76.CosmicTheme.'+variant)/'v2'
        save(root/'font','(family: "OPPO Sans", weight: Normal, stretch: Normal, style: Normal,)\n')
        save(root/'cursor_theme','Some("Bibata-Modern-Ice")\n')
        save(root/'icon_theme','"Colloid-Dark"\n' if 'Dark' in variant else '"Colloid"\n')
    legacy=GREETER/'.config/cosmic/com.system76.CosmicTk/v1/interface_font'
    if not legacy.is_symlink():
        save(legacy,'(family: "OPPO Sans", weight: Normal, stretch: Normal, style: Normal,)\n')
    save(GREETER/'.icons/default/index.theme','[Icon Theme]\nInherits=Bibata-Modern-Ice\n')
    for name in ICONS:
        theme = GREETER/'.local/share/icons'/name
        sync(STATE/name,theme)
        login_icons(theme)


def covered_by_boot_timer():
    # The bundled timer performs the same full scan at OnBootSec=50s.
    # Path changes during boot normally fire just as the login UI is loading.
    # Missing trigger information, a stopped timer or a manual run must not
    # suppress a repair. Leave a margin before the timer's own activation.
    if os.getenv('TRIGGER_UNIT') != 'dam-greeter.path' or time.monotonic() >= 45:
        return False
    try:
        return sp.run(['/usr/bin/systemctl', '--system', 'is-active', '--quiet',
                       'dam-greeter.timer'], timeout=2).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def main():
    if covered_by_boot_timer():
        print('登录外观启动检查由 dam-greeter.timer 合并执行')
        return
    if pwd.getpwnam(ACCOUNT).pw_uid!=1000:
        raise SystemExit('账户已经变化')
    save(Path('/etc/fonts/conf.d/51-inter-display-oppo.conf'),(BASE/'51-inter-display-oppo.conf').read_bytes())
    # Missing files are restored without downgrading fonts installed by the OS.
    for rel in ASSETS:
        path=Path('/usr/share')/rel
        if path.is_symlink() or path.resolve()!=path:
            raise ValueError('保留重定向的系统目录')
        sync(STATE/rel,path)
    icon=Path('/var/lib/AccountsService/icons')/ACCOUNT
    save(icon,(STATE/'avatar.png').read_bytes())
    user='/org/freedesktop/Accounts/User1000'
    def account_prop(prop,method,value):
        cmd=['/usr/bin/busctl','--system','get-property','org.freedesktop.Accounts',user,
             'org.freedesktop.Accounts.User',prop]
        result=sp.check_output(cmd,text=True).strip()
        if value not in result:
            sp.run(cmd[:2]+['call']+cmd[3:6]+[method,'s',value],check=True)
    account_prop('IconFile','SetIconFile',str(icon))
    as_greeter()
    print('登录主题、头像、系统字体及光标已检查')


if __name__=='__main__':
    main()
