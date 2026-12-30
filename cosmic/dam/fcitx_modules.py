"""Maintain independent per-version Fcitx 5 addons. Never stop an active input session."""
import sys
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import packages
from .engine import put

@dataclass(frozen=True)
class Addon:
    folder: str
    name: str
    assets: tuple[str, ...]
    title: str
    purpose: str
    legacy: str

    @property
    def module(self):
        return f'lib{self.name}.so'


ADDONS = {
    'fcitx-tray': Addon('cosmic-wowtype-settings', 'notificationitem',
        ('build-tray', 'tray.patch', 'tray-icon.h'), 'Fcitx 5 托盘', '中、A、US 线框图标',
        'c39f01035833cdea6ea08eeab0c5c75c68c5233a70cf8cf197d64548d2a2b501'),
    'fcitx-wps': Addon('wps-fcitx5', 'classicui',
        ('build-classicui', 'classicui.patch'), 'WPS 输入法候选窗', 'XWayland 缩放与鼠标选词',
        'ac649afc23650a2db3bb2ce927a03f0b2f086b393ce09f54ba80c74b57baea96'),
}

SDK = {
    'fcitx5-modules': ['libfcitx5core-dev', 'libfcitx5config-dev', 'libfcitx5utils-dev'],
    'librsvg2-2': ['librsvg2-dev'],
    'libxcb-util1': ['libxcb-util-dev'],
    'libxcb-ewmh2': ['libxcb-ewmh-dev'],
    **{'libxcb-'+name: ['libxcb-'+name+'-dev']
       for name in ('icccm4', 'keysyms1', 'randr0', 'xinerama0')},
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed(key):
    result = subprocess.run(['dpkg-query', '-W',
        '-f=${binary:Package}\\t${db:Status-Status}\\t${Version}\\t${source:Version}\\n',
        *packages.INPUTS[key]], capture_output=True, text=True, timeout=15)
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
    for runtime, devs in SDK.items():
        if runtime not in versions:
            continue
        version = versions[runtime][0]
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


def build(root, versions, work, addon):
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
    output = work/addon.module
    subprocess.run([root/addon.assets[0], source, output], env=headers(work, versions),
                   cwd=work, check=True, timeout=1200)
    # Load in a separate process so a bad module cannot bring down DAM or Fcitx.
    subprocess.run(['/usr/bin/python3', '-I', '-c',
                    'import ctypes,sys; getattr(ctypes.CDLL(sys.argv[1]),sys.argv[2])',
                    output, 'fcitx_addon_factory_instance_' + addon.name], check=True, timeout=15)
    return output.read_bytes()


class Task:
    def __init__(self, home, key):
        self.key = key
        self.addon = ADDONS[key]
        self.root = home/'.local/lib'/self.addon.folder
        self.wrapper = home/'.local/lib/wps-fcitx5/fcitx5-wps'
        self.ready = self.root/'modules/ready.json'

    def inputs(self):
        return dict(packages=installed(self.key), recipe={f:digest(self.root/f) for f in self.addon.assets},
                    builder=digest(Path(__file__)))

    def path(self, version):
        return self.ready.parent/version.replace(':', '_')/self.addon.module

    def matches(self, version):
        path = self.path(version)
        return (path.is_file() and not path.is_symlink() and (path.parent/'sha256').is_file()
                and (path.parent/'sha256').read_bytes() == f'{digest(path)}  {self.addon.module}\n'.encode())

    def configured(self):
        return (self.wrapper.is_file() and os.access(self.wrapper, os.X_OK)
                and f'{self.addon.folder}/modules/'.encode() in self.wrapper.read_bytes())

    def component(self):
        patch = self.addon.assets[1]
        if not (self.root/patch).is_file():
            return None
        versions = installed(self.key)
        if 'fcitx5-modules' not in versions:
            return None
        version = versions['fcitx5-modules'][0]
        valid = self.configured() and self.matches(version)
        return dict(target=self.addon.title, package='fcitx5-modules', version=version,
                    native=False, flags=[], valid=valid, binary=digest(self.path(version)) if valid else None,
                    patches={patch:dict(category='功能定制', purpose=self.addon.purpose,
                            decision='apply' if valid else 'unknown', sha256=digest(self.root/patch))})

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
        if len(versions) != len(packages.INPUTS[self.key]):
            raise ValueError('运行库不完整，暂不发布')
        version = versions['fcitx5-modules'][0]
        path = self.path(version)
        if any(p.is_symlink() for p in (self.root, self.ready.parent, path.parent, self.ready)):
            raise ValueError('拒绝写入符号链接')
        legacy = self.wrapper.parent/self.addon.module
        if legacy.is_symlink() or (legacy.exists() and digest(legacy) != self.addon.legacy):
            raise ValueError('保留自定义输入法模块，请先核对 ' + str(legacy))
        receipt = json.dumps(inputs, sort_keys=True).encode()
        if self.ready.is_file() and self.ready.read_bytes() == receipt and self.matches(version):
            print(self.addon.title, '模块已通过校验，跳过编译', version)
        else:
            print('按系统版本构建', self.addon.title, version, flush=True)
            with tempfile.TemporaryDirectory(prefix='dam-fcitx-') as tmp:
                data = build(self.root, versions, Path(tmp), self.addon)
            if not data or self.inputs() != inputs or packages.installing():
                raise ValueError('构建期间软件包或补丁发生变化，取消发布')
            put(path, data, 0o644)
            put(path.parent/'sha256', f'{hashlib.sha256(data).hexdigest()}  {self.addon.module}\n'.encode())
            if not self.matches(version):
                raise ValueError('输入法模块发布校验失败')
            put(self.ready, receipt)
            print(self.addon.title, '已安装，下次启动输入法时加载', version)
        if legacy.is_file() and not legacy.is_symlink() and digest(legacy) == self.addon.legacy:
            legacy.unlink()


if __name__ == '__main__':
    Task(Path.home(), sys.argv[1]).maintain()
