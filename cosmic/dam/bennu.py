"""Build just the Bennu UI against the release corresponding to the installed deb."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

from .engine import put
from .bennu_probe import probe

ASSETS = Path(__file__).resolve().parents[1]/'bennu'
PATCH = ASSETS/'dot-hidden.patch'
STOCK = Path('/usr/bin/bennu')
HELPERS = Path('/usr/lib/bennu')
BASE_COMMIT = '63cc328384e78451ff8452ad0846aa40298bafe3'
UPSTREAM = 'https://github.com/nsjsv/Bennu.git'
# Only replace the original per-user wrapper or one installed by DAM.
LEGACY = '3758592448c42e7d0edbbe51105a0b04c33d2cd8d84c73865ed04215d15597a2'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stamp(path):
    s = path.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def installed():
    result = subprocess.run(['/usr/bin/dpkg-query', '-W', '-f=${db:Status-Status}\\t${Version}', 'bennu'],
                            capture_output=True, text=True, timeout=10)
    state, _, version = result.stdout.partition('\t')
    if not result.returncode and state == 'installed' and STOCK.is_file():
        return version


def tag(version):
    match = re.fullmatch(r'(?:\d+:)?(\d+\.\d+\.\d+)(?:-\d[\w.+~]*)?', version)
    if not match:
        raise ValueError('无法确定 Bennu 的正式版标签 '+version)
    return 'v'+match[1]


def build_env(work, cache):
    env = dict(os.environ, RUSTUP_TOOLCHAIN='stable', CARGO_TARGET_DIR=str(cache/'target'),
               CARGO_PROFILE_RELEASE_OPT_LEVEL='2', CARGO_PROFILE_RELEASE_LTO='false',
               CARGO_PROFILE_RELEASE_CODEGEN_UNITS='16', CARGO_PROFILE_DEV_DEBUG='0',
               GIT_TERMINAL_PROMPT='0')
    # Use installed headers when possible. Otherwise extract the matching dev packages
    # without installing them, running maintainer scripts or requiring root.
    missing = []
    for dev, runtime in [('libasound2-dev','libasound2t64'), ('libacl1-dev','libacl1'),
                         ('libattr1-dev','libattr1'), ('libdav1d-dev','libdav1d7')]:
        if subprocess.run(['dpkg-query','-W','-f=${db:Status-Status}',dev],
                          capture_output=True, text=True).stdout != 'installed':
            version = subprocess.check_output(['dpkg-query','-W','-f=${Version}',runtime], text=True)
            missing.append(dev+'='+version)
    if not missing:
        return env
    deps = work/'deps'
    subprocess.run(['apt-get','-o','Acquire::Retries=2','download',*missing], cwd=work, check=True)
    for deb in work.glob('*.deb'):
        subprocess.run(['dpkg-deb','-x',deb,deps], check=True)
    arch = subprocess.check_output(['dpkg-architecture','-qDEB_HOST_MULTIARCH'], text=True).strip()
    lib = deps/'usr/lib'/arch
    for so in lib.glob('*.so'):
        if so.is_symlink() and not so.exists():
            target = Path('/usr/lib')/arch/so.readlink().name
            if not target.is_file():
                raise ValueError('找不到系统运行库 '+str(target))
            so.unlink()
            so.symlink_to(target)
    for key, path in [('PKG_CONFIG_PATH',lib/'pkgconfig'), ('CPATH',deps/'usr/include'),
                      ('LIBRARY_PATH',lib)]:
        env[key] = str(path) + (os.pathsep+env[key] if env.get(key) else '')
    return env


def apply_patch(source):
    """Allow changed surroundings without accepting fuzz or unresolved hunks."""
    if subprocess.run(['git','apply','--check',PATCH], cwd=source, capture_output=True).returncode == 0:
        subprocess.run(['git','apply',PATCH], cwd=source, check=True)
        return
    # A shallow clone may not contain the original blob IDs used by --3way.
    print('上游代码有改动，尝试基于原始提交进行三方合并', flush=True)
    subprocess.run(['git','fetch','--quiet','--no-tags','--depth=1','origin',BASE_COMMIT],
                   cwd=source, check=True, timeout=300, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
    subprocess.run(['git','apply','--3way',PATCH], cwd=source, check=True)


def build(version, work, cache):
    release = tag(version)
    source = work/'source'
    env = build_env(work, cache)
    subprocess.run(['git','clone','--quiet','--depth=1','--branch',release,UPSTREAM,source],
                   check=True, env=env, timeout=300)

    def run(*args, capture=False):
        return subprocess.run(args, cwd=source, env=env, check=True, text=True,
                              stdout=subprocess.PIPE if capture else None).stdout

    commit = run('git','rev-parse','HEAD',capture=True).strip()
    tagged = run('git','rev-parse','refs/tags/'+release+'^{commit}',capture=True).strip()
    manifest = tomllib.loads((source/'Cargo.toml').read_text())
    if commit != tagged or manifest['workspace']['package']['version'] != release[1:]:
        raise ValueError('Bennu 标签与源码版本不一致')
    print('Bennu', release, commit, flush=True)
    apply_patch(source)
    run('cargo','test','--locked','-p','file-core','--test','dot_hidden')
    run('cargo','build','--locked','--release','-p','app-ui')
    exe = cache/'target/release/app-ui'
    if run(exe,'--version',capture=True).strip() != 'bennu '+release[1:]:
        raise ValueError('Bennu 编译产物版本不匹配')
    return exe, commit


class Task:
    def __init__(self, home):
        self.home = home
        self.root = home/'.local/lib/bennu-hidden'
        self.cache = home/'.cache/desktop-appearance-manager/bennu'
        self.exe = self.root/'bin/bennu'
        self.ready = self.root/'ready.json'
        self.disabled = self.root/'disabled'
        self.launcher = home/'.local/bin/bennu'
        self.service = home/'.local/share/dbus-1/services/io.github.nsjsv.Bennu.service'
        self.helpers = self.root/'lib/bennu'

    def record(self):
        try:
            data = json.loads(self.ready.read_bytes())
            if isinstance(data,dict):
                return data
        except (OSError,ValueError):
            pass
        return {}

    def helpers_available(self):
        return self.helpers.resolve() == HELPERS and all(
            os.access(HELPERS/name, os.X_OK) for name in
            ('bennu-confine','bennu-decoder','bennu-searchd'))

    def valid(self, version, full=False):
        record = self.record()
        return bool(version and record.get('version') == version and not record.get('native') and
                    record.get('sha256') and
                    record.get('patch') == digest(PATCH) and
                    not self.exe.is_symlink() and os.access(self.exe, os.X_OK) and
                    record.get('stamp') == stamp(self.exe) and
                    (not full or record.get('sha256') == digest(self.exe)) and
                    self.helpers_available())

    def native(self, version):
        record = self.record()
        return bool(version and record.get('version') == version and record.get('native') is True
                    and record.get('probe') == 'pass' and record.get('stock') == stamp(STOCK)
                    and record.get('sha256') == digest(STOCK))

    def resolve(self):
        if not self.disabled.exists() and self.valid(installed()):
            return self.exe
        return STOCK

    def component(self):
        version = installed()
        if not version:
            return None
        native = self.native(version)
        valid = native or (self.valid(version, full=True) and os.access(self.launcher, os.X_OK)
                 and self.launcher.read_bytes() == (ASSETS/'launcher').read_bytes()
                 and self.service.is_file() and self.service.read_bytes() == self.service_data())
        flags = ['disabled'] if self.disabled.exists() else []
        decision = 'tested' if native else ('apply' if valid else 'unknown')
        if flags:
            decision = 'off'
        return dict(target='Bennu', package='bennu', version=version, valid=valid,
                    native=native, flags=flags, binary=self.record().get('sha256') if valid else None,
                    patches={'dot-hidden.patch': dict(category='功能定制', purpose='按目录读取 .hidden 名单',
                             decision=decision, sha256=digest(PATCH))})

    def check_paths(self):
        if any(path.is_symlink() for path in
               (self.root, self.exe.parent, self.helpers.parent, self.exe, self.ready)):
            raise ValueError('Bennu 维护路径不能是符号链接')
        if self.helpers.is_symlink() and self.helpers.resolve() != HELPERS:
            raise ValueError('保留自定义 Bennu 配套程序')
        if not self.helpers.is_symlink() and self.helpers.exists():
            raise ValueError('Bennu 配套程序目录已占用')
        for path in (self.launcher, self.service):
            if path.is_symlink():
                raise ValueError('保留已有链接 '+str(path))
        if self.launcher.exists() and digest(self.launcher) not in (
                LEGACY, digest(ASSETS/'launcher'), self.record().get('launcher')):
            raise ValueError('保留已有启动脚本 '+str(self.launcher))
        if self.service.exists() and self.service.read_bytes() != self.service_data():
            raise ValueError('保留已有 D-Bus 入口 '+str(self.service))

    def service_data(self):
        return ('[D-BUS Service]\nName=io.github.nsjsv.Bennu\n'
                f'Exec={self.launcher} --activation-service\n').encode()

    def maintain(self):
        version = installed()
        if not version or self.disabled.exists():
            print('Bennu 未安装、更新未完成或已停用')
            return
        self.check_paths()
        # Test the installed binary before requiring old helpers, a release tag or Cargo.
        # Only definitive results survive the next maintenance run.
        record = self.record()
        stock = stamp(STOCK)
        if self.native(version):
            print('Bennu 官方版已通过 .hidden 对照测试，保持使用系统版', version)
            return
        result = record.get('probe')
        if not (result == 'fail' and record.get('version') == version and record.get('stock') == stock):
            result = probe(STOCK)
            label = {'fail':'未遵循隐藏名单，继续维护补丁', 'pass':'通过'}
            print('Bennu 官方版 .hidden 行为检测', label.get(result, '无法确认，下次巡检重试'), flush=True)
            if installed() != version or stamp(STOCK) != stock or self.disabled.exists():
                raise ValueError('检测期间 Bennu 已变化，跳过发布')
            if result == 'pass':
                receipt = dict(version=version, native=True, probe=result, stock=stock,
                               sha256=digest(STOCK), launcher=record.get('launcher'))
                put(self.ready, json.dumps(receipt, sort_keys=True).encode())
                print('Bennu 官方版原生支持 .hidden，已暂停补丁，下次启动使用系统版', version)
                return
        if not self.helpers.is_symlink():
            self.helpers.parent.mkdir(parents=True,exist_ok=True)
            self.helpers.symlink_to(HELPERS)
        if not self.helpers_available():
            raise ValueError('Bennu 配套程序不完整，保留系统版')
        if not self.valid(version, full=True):
            patch = digest(PATCH)
            self.cache.mkdir(parents=True,exist_ok=True)
            self.exe.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=self.cache) as tmp:
                output, commit = build(version, Path(tmp), self.cache)
                with tempfile.TemporaryDirectory(dir=self.exe.parent) as staging:
                    new = Path(staging)/'bennu'
                    shutil.copyfile(output, new)
                    new.chmod(0o755)
                    sha = digest(new)
                    self.check_paths()
                    if (installed() != version or stamp(STOCK) != stock or digest(PATCH) != patch or
                            self.disabled.exists() or not self.helpers_available()):
                        raise ValueError('构建期间 Bennu 或补丁已变化，跳过发布')
                    new.replace(self.exe)
            record = dict(version=version, patch=patch, commit=commit, sha256=sha,
                          stamp=stamp(self.exe), launcher=digest(ASSETS/'launcher'))
            print('已重建 Bennu，完全退出后再打开生效',version)
        else:
            print('Bennu 补丁已匹配，无需重新编译',version)
        record.update(native=False, probe=result, stock=stock)
        put(self.ready, json.dumps(record, sort_keys=True).encode())
        put(self.launcher,(ASSETS/'launcher').read_bytes(),0o755)
        if not os.access(self.launcher, os.X_OK):
            self.launcher.chmod(0o755)
        put(self.service,self.service_data(),0o644)


if __name__ == '__main__':
    Task(Path.home()).maintain()
