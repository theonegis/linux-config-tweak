"""Rebuild only the Fcitx notification module. Never stop an active input session."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import packages
from .engine import put

MODULE = 'libnotificationitem.so'
ASSETS = ('build-tray', 'tray.patch', 'tray-icon.h')
# Only retire the one pre-DAM binary, never a locally modified addon.
LEGACY = 'c39f01035833cdea6ea08eeab0c5c75c68c5233a70cf8cf197d64548d2a2b501'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed():
    result = subprocess.run(['dpkg-query', '-W',
        '-f=${binary:Package}\\t${db:Status-Status}\\t${Version}\\t${source:Version}\\n',
        *packages.INPUTS['fcitx-tray']], capture_output=True, text=True, timeout=15)
    versions = {}
    for line in result.stdout.splitlines():
        name, status, version, source = line.split('\t')
        if status == 'installed':
            versions[name.split(':')[0]] = [version, source]
    return versions


def headers(work, versions):
    """Use matching SDKs, or extract only their files into the disposable build tree."""
    env = os.environ.copy()
    missing = []
    for runtime in ('fcitx5-modules', 'librsvg2-2'):
        version = versions[runtime][0]
        devs = (['libfcitx5core-dev', 'libfcitx5config-dev', 'libfcitx5utils-dev']
                if runtime == 'fcitx5-modules' else ['librsvg2-dev'])
        current = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Status} ${Version}\\n', *devs],
                                 text=True, capture_output=True)
        if current.returncode or current.stdout.splitlines() != ['installed ' + version] * len(devs):
            missing.extend(name + '=' + version for name in devs)
    if not missing:
        return env
    deps = work/'headers'
    subprocess.run(['apt-get', '-o', 'Acquire::Retries=2', 'download', *missing],
                   cwd=work, check=True, timeout=240)
    for deb in work.glob('*.deb'):
        subprocess.run(['dpkg-deb', '-x', deb, deps], check=True)
    arch = subprocess.check_output(['dpkg-architecture', '-qDEB_HOST_MULTIARCH'], text=True).strip()
    lib = deps/'usr/lib'/arch
    for so in lib.glob('*.so'):
        if so.is_symlink() and not so.exists():
            target = Path('/usr/lib')/arch/so.readlink().name
            if not target.is_file():
                raise ValueError('缺少匹配的运行库 ' + str(target))
            so.unlink()
            so.symlink_to(target)
    # Fcitx ships absolute includedir/libdir; librsvg uses prefix.
    for pc in (lib/'pkgconfig').glob('*.pc'):
        pc.write_text(pc.read_text().replace('=/usr', '=' + str(deps/'usr')))
    env['PKG_CONFIG_PATH'] = str(lib/'pkgconfig')
    return env


def build(root, versions, work):
    source_version = versions['fcitx5-modules'][1]
    # APT checks pre-existing files against its signed Sources index. Keep
    # only one upstream tarball, never a patched checkout or build products.
    upstream = source_version.split(':')[-1].rsplit('-', 1)[0]
    archive = work/f'fcitx5_{upstream}.orig.tar.xz'
    cache = Path.home()/'.cache/desktop-appearance-manager/fcitx-tray/orig.tar.xz'
    if cache.is_file() and not cache.is_symlink() and cache.with_suffix('.name').is_file() and (
            cache.with_suffix('.name').read_text() == archive.name):
        shutil.copyfile(cache, archive)
    subprocess.run(['apt-get', '-o', 'Acquire::Retries=2', 'source', '--only-source',
                    'fcitx5=' + source_version], cwd=work, check=True, timeout=1200)
    if archive.is_file():
        put(cache, archive.read_bytes())
        put(cache.with_suffix('.name'), archive.name.encode())
    source, = (p for p in work.glob('fcitx5-*') if (p/'debian/changelog').is_file())
    output = work/MODULE
    subprocess.run([root/'build-tray', source, output], env=headers(work, versions),
                   cwd=work, check=True, timeout=300)
    # Load in a separate process so a bad module cannot bring down DAM or Fcitx.
    subprocess.run(['/usr/bin/python3', '-I', '-c',
                    'import ctypes,sys; ctypes.CDLL(sys.argv[1]).fcitx_addon_factory_instance_notificationitem',
                    output], check=True, timeout=15)
    return output.read_bytes()


class Task:
    def __init__(self, home):
        self.root = home/'.local/lib/cosmic-wowtype-settings'
        self.wrapper = home/'.local/lib/wps-fcitx5/fcitx5-wps'
        self.ready = self.root/'modules/ready.json'

    def inputs(self):
        return dict(packages=installed(), recipe={f:digest(self.root/f) for f in ASSETS},
                    builder=digest(Path(__file__)))

    def path(self, version):
        return self.ready.parent/version.replace(':', '_')/MODULE

    def matches(self, version):
        path = self.path(version)
        return (path.is_file() and not path.is_symlink() and (path.parent/'sha256').is_file()
                and (path.parent/'sha256').read_bytes() == f'{digest(path)}  {MODULE}\n'.encode())

    def configured(self):
        return (self.wrapper.is_file() and os.access(self.wrapper, os.X_OK)
                and b'cosmic-wowtype-settings/modules/' in self.wrapper.read_bytes())

    def component(self):
        if not (self.root/'tray.patch').is_file():
            return None
        versions = installed()
        if 'fcitx5-modules' not in versions:
            return None
        version = versions['fcitx5-modules'][0]
        valid = self.configured() and self.matches(version)
        return dict(target='Fcitx 5 托盘', package='fcitx5-modules', version=version,
                    native=False, flags=[], valid=valid, binary=digest(self.path(version)) if valid else None,
                    patches={'tray.patch':dict(category='功能定制', purpose='中、A、US 线框图标',
                            decision='apply' if valid else 'unknown', sha256=digest(self.root/'tray.patch'))})

    def maintain(self):
        if packages.installing():
            raise RuntimeError('系统仍在安装软件包，稍后重试')
        inputs = self.inputs()
        versions = inputs['packages']
        if 'fcitx5-modules' not in versions:
            print('未安装 Fcitx 5 模块，跳过')
            return
        if not self.configured():
            raise ValueError('未启用版本隔离的输入法启动器，保留原安装')
        if len(versions) != len(packages.INPUTS['fcitx-tray']):
            raise ValueError('运行库不完整，暂不发布')
        version = versions['fcitx5-modules'][0]
        path = self.path(version)
        if any(p.is_symlink() for p in (self.root, self.ready.parent, path.parent, self.ready)):
            raise ValueError('拒绝写入符号链接')
        legacy = self.wrapper.parent/MODULE
        if legacy.is_symlink() or (legacy.exists() and digest(legacy) != LEGACY):
            raise ValueError('保留自定义托盘模块，请先核对 ' + str(legacy))
        receipt = json.dumps(inputs, sort_keys=True).encode()
        if self.ready.is_file() and self.ready.read_bytes() == receipt and self.matches(version):
            print('Fcitx 5 托盘模块已通过校验，跳过编译', version)
        else:
            print('按系统版本构建 Fcitx 5 托盘模块', version, flush=True)
            with tempfile.TemporaryDirectory(prefix='dam-fcitx-') as tmp:
                data = build(self.root, versions, Path(tmp))
            if not data or self.inputs() != inputs or packages.installing():
                raise ValueError('构建期间软件包或补丁发生变化，取消发布')
            put(path, data, 0o644)
            put(path.parent/'sha256', f'{hashlib.sha256(data).hexdigest()}  {MODULE}\n'.encode())
            if not self.matches(version):
                raise ValueError('托盘模块发布校验失败')
            put(self.ready, receipt)
            print('Fcitx 5 托盘已安装，下次启动输入法时加载', version)
        if legacy.is_file() and not legacy.is_symlink() and digest(legacy) == LEGACY:
            legacy.unlink()


if __name__ == '__main__':
    Task(Path.home()).maintain()
