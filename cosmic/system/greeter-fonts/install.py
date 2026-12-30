"""Generate a login-only fontdb catalogue. Never change the system font tree."""
import grp
import os
import pwd
import subprocess
from pathlib import Path
import stat
import sys
import tempfile
from xml.sax.saxutils import escape
import shlex

DEST = Path('/usr/local/lib/dam-greeter-fonts')
SYSTEM = Path('/usr/share/fonts')
# /usr/share/fonts/OPPOSans is user-owned on this machine. Only use the
# administrator's identical DAM copies, excluding the private OPPO Sans 4 file.
OPPO = Path('/var/lib/dam-appearance/fonts/OPPOSans')
FONTS = (
    *(OPPO / f'OPPOSans-{w}.ttf' for w in ('Regular', 'Medium', 'Bold')),
    *(SYSTEM / f'opentype/inter/{family}-{w}.otf'
      for family in ('Inter', 'InterDisplay') for w in ('Regular', 'Medium', 'SemiBold', 'Bold')),
    *(SYSTEM / f'opentype/fira/FiraSans-{w}.otf' for w in ('Regular', 'Medium', 'Bold')),
    *(SYSTEM / f'opentype/noto/NotoSansCJK-{w}.ttc' for w in ('Regular', 'Bold')),
    *(SYSTEM / f'truetype/dejavu/{family}.ttf'
      for family in ('DejaVuSans', 'DejaVuSansMono', 'DejaVuSerif')),
    *(SYSTEM / f'truetype/noto/NotoSans{suffix}-Regular.ttf'
      for suffix in ('', 'Symbols', 'Symbols2', 'Math', 'Arabic', 'Hebrew', 'Thai', 'Devanagari')),
    SYSTEM / 'truetype/noto/NotoColorEmoji.ttf',
    SYSTEM / 'opentype/font-awesome/FontAwesome.otf',
    SYSTEM / 'truetype/glyphicons/glyphicons-halflings-regular.ttf',
)


def files(root):
    # fontdb reads directories directly. An fc-cache or <rejectfont> rule is
    # insufficient, and including /etc/fonts/fonts.conf re-adds all fonts.
    config = f"""<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>{escape(str(root / 'fonts'))}</dir>
  <cachedir prefix="xdg">fontconfig</cachedir>
  <alias><family>sans-serif</family><prefer><family>OPPO Sans</family></prefer></alias>
  <alias><family>system-ui</family><prefer><family>OPPO Sans</family></prefer></alias>
  <alias><family>monospace</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>
  <alias><family>serif</family><prefer><family>DejaVu Serif</family></prefer></alias>
  <alias><family>emoji</family><prefer><family>Noto Color Emoji</family></prefer></alias>
</fontconfig>
"""
    # The login wrapper sources this before exec. Keep the lock screen and
    # explicit caller overrides untouched. A missing font must fail open.
    paths = [root / 'fonts.conf', *(root / 'fonts' / f.name for f in FONTS)]
    checks = '\n'.join(f'   [ -f {shlex.quote(str(p))} ] && [ -r {shlex.quote(str(p))} ] &&'
                        for p in paths)
    selector = f"""# DAM login-only fonts
if [ -z "${{FONTCONFIG_FILE:-}}" ] && [ "$(/usr/bin/id -un 2>/dev/null)" = cosmic-greeter ] &&
{checks}
   [ -r {shlex.quote(str(root / 'fonts'))} ] && [ -x {shlex.quote(str(root / 'fonts'))} ]; then
    export FONTCONFIG_FILE={shlex.quote(str(root / 'fonts.conf'))}
fi
"""
    return {'fonts.conf': config, 'select.sh': selector}


def trusted(path, owner, directory=True):
    st = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    # DAM stores this asset directory as root:root 0775. Reject a writable
    # group if even one non-root local account belongs to it.
    writable = st.st_mode & 0o022
    if (path == OPPO and writable == 0o020 and st.st_gid == 0
            and not (set(grp.getgrgid(0).gr_mem) - {'root'})
            and not any(u.pw_gid == 0 and u.pw_uid for u in pwd.getpwall())):
        writable = 0
    if (st.st_uid != owner or not kind(st.st_mode) or writable
            or not st.st_mode & 0o004 or (directory and not st.st_mode & 0o001)):
        raise ValueError(f'目录或文件权限不符合要求 {path}')


def check_sources():
    for source in FONTS:
        for parent in source.parents:
            trusted(parent, 0)
        trusted(source, 0, directory=False)


def verify(root):
    owner = 0 if root == DEST else os.geteuid()
    trusted(root, owner)
    trusted(root / 'fonts', owner)
    expected = files(root)
    if {p.name for p in root.iterdir()} != {*expected, 'fonts'}:
        raise ValueError('安装目录有其他文件，已保留')
    for name, content in expected.items():
        path = root / name
        trusted(path, owner, directory=False)
        if path.read_bytes() != content.encode():
            raise ValueError(f'保留已有文件 {path}')
    if {p.name for p in (root / 'fonts').iterdir()} != {p.name for p in FONTS}:
        raise ValueError('字体目录已变更，已保留')
    for source in FONTS:
        path = root / 'fonts' / source.name
        if not path.is_symlink() or path.readlink() != source:
            raise ValueError(f'字体链接已变更 {path}')


def install(root):
    if root.exists() or root.is_symlink():
        verify(root)
        return
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / 'profile'
        stage.mkdir()
        (stage / 'fonts').mkdir()
        for source in FONTS:
            (stage / 'fonts' / source.name).symlink_to(source)
        for name, content in files(root).items():
            path = stage / name
            path.write_bytes(content.encode())
            path.chmod(0o644)
        (stage / 'fonts').chmod(0o755)
        stage.chmod(0o755)
        stage.rename(root)
    verify(root)


def restore(root):
    if not root.exists() and not root.is_symlink():
        return
    verify(root)
    (root / 'select.sh').unlink()
    (root / 'fonts.conf').unlink()
    for source in FONTS:
        (root / 'fonts' / source.name).unlink()
    (root / 'fonts').rmdir()
    root.rmdir()


def preflight():
    # Exercise the generated profile without creating any system files.
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / 'profile'
        install(trial)
        subprocess.run(['/bin/sh', '-n', str(trial / 'select.sh')], check=True)
        env = dict(os.environ, FONTCONFIG_FILE=str(trial / 'fonts.conf'),
                   XDG_CACHE_HOME=tmp, HOME=tmp)
        result = subprocess.check_output(['/usr/bin/fc-list', '-f', '%{file}\n'], env=env, text=True)
        if {Path(name).resolve() for name in result.splitlines()} != set(FONTS):
            raise ValueError('实际字体清单与预期不一致')
        restore(trial)


def main():
    actions = ('install', 'verify', 'restore', '--check')
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        sys.exit('用法 install.py --check|install|verify|restore')
    action = sys.argv[1]
    if action in ('install', 'restore') and os.geteuid() != 0:
        sys.exit('安装或移除登录字体配置需要管理员权限')
    for parent in DEST.parents:
        trusted(parent, 0)
    if action == 'restore':
        restore(DEST)
        print('已移除登录专用字体目录，原字体未变更')
        return
    check_sources()
    if action == '--check':
        if DEST.exists() or DEST.is_symlink():
            verify(DEST)
        preflight()
    else:
        if action == 'install':
            install(DEST)
        verify(DEST)
    print('已核对登录界面专用字体', len(FONTS))


if __name__ == '__main__':
    main()
