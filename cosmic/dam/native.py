"""Evidence for optional compatibility fixes. No version allowlist."""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp

from .engine import put

SEQUENCES = [str(d)+'\ufe0f\u20e3' for d in range(10)] + ['🎉','👍🏽','😀']


def digit_free(plain, emoji):
    """Require missing standalone digits AND a single glyph per emoji."""
    rows = emoji.splitlines()
    return (plain.split() == ['0123456789:'] + ['0']*10 and len(rows) == len(SEQUENCES)
            and all(re.fullmatch(re.escape(s)+r': [1-9][0-9]*', row)
                    for s,row in zip(SEQUENCES,rows)))


def menu(record, fingerprint, run):
    key = fingerprint()
    try:
        previous = json.loads(record.read_bytes())
        if (isinstance(previous,dict) and previous.get('key') == key
                and previous.get('decision') in ('tested','apply')):
            return previous['decision']
    except (ValueError,OSError):
        pass
    result = run()
    if fingerprint() != key:
        raise ValueError('终端或输入法在测试期间发生变化')
    decision = {'pass':'tested','fail':'apply'}.get(result,'unknown')
    if decision != 'unknown':
        put(record,json.dumps(dict(key=key,decision=decision)).encode())
    return decision


def terminal_key():
    from . import bennu_probe
    paths = [Path('/usr/bin')/n for n in ('cosmic-term','cosmic-comp','fcitx5')]
    paths += list(Path('/usr/lib').glob('*/fcitx5/libwaylandim.so'))
    def stamp(p):
        s = p.stat()
        return (str(p),s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    content = repr([stamp(p) for p in paths]).encode()
    return hashlib.sha256(content+Path(bennu_probe.__file__).read_bytes()).hexdigest()


def summary(home):
    """Read deployment evidence only. Never run GUI probes from a status command."""
    root = home/'.local/state/desktop-appearance-manager/native'
    lib = home/'.local/lib'
    pending = '待核验'
    def read(path):
        try:
            obj = json.loads(path.read_bytes())
            if isinstance(obj,dict):
                return obj
        except (OSError,ValueError):
            pass
        return {}

    def digest(file):
        with file.open('rb') as data:
            return hashlib.file_digest(data,'sha256').hexdigest()

    def features(data):
        names = dict(digits='数字', body='正文', font='富文本', han='中文', popup='弹窗',
                     button='按钮', cards='卡片')
        kinds = dict(upstream='上游', tested='原生验证通过', apply='补丁')
        if not isinstance(data,dict) or not data:
            return pending
        return '，'.join(names[k]+'·'+kinds.get(str(data[k]),pending) for k in names if k in data) or pending

    rows = {}
    if Path('/usr/bin/cosmic-term').exists():
        menu_data = read(root/'terminal.json')
        rows['终端菜单'] = pending
        try:
            if menu_data.get('key')==terminal_key():
                rows['终端菜单'] = {'tested':'官方版可新建标签','apply':'官方菜单立即关闭，需补丁'}.get(
                    str(menu_data.get('decision')), pending)
        except OSError:
            pass
    for task,label,target in [('wechat','微信 Emoji 字体',home/'.config/wechat-fonts/fonts.conf'),
                              ('notifications','通知弹窗',home/'.local/bin/cosmic-notifications')]:
        data = read(root/(task+'.json'))
        if not data:
            continue
        rows[label] = pending
        try:
            packages = [line.split()[1].split('=')[0] for line in data['packages'].splitlines()]
            if not packages or any(not re.fullmatch('[a-z0-9][a-z0-9+.:\\-]+',p) for p in packages):
                continue
            actual = sp.check_output(['/usr/bin/dpkg-query','-W',
                '-f=${db:Status-Status} ${binary:Package}=${Version}\\n', *packages],text=True,timeout=5)
            if actual.strip()==data['packages'] and digest(target)==data.get('sha256'):
                rows[label] = features(data.get('features'))
        except (OSError,IndexError,KeyError,AttributeError,sp.SubprocessError):
            pass
    tabler = lib/'cosmic-tabler-icons'
    if tabler.is_dir():
        data = read(tabler/'ready.json')
        rows['通知历史'] = pending
        try:
            version = sp.check_output(['/usr/bin/dpkg-query','-W','-f=${Version} ${source:Version}',
                                       'cosmic-applets'],text=True,timeout=5).split()
            s = (tabler/'cosmic-applets').stat()
            if data.get('package')==version and data.get('stamp')==[s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]:
                rows['通知历史'] = features(data.get('history'))+'，保留顶栏图标'
        except (OSError,sp.SubprocessError):
            pass
    overview = lib/'cosmic-icon-fix/maintenance/maintain.py'
    if overview.is_file():
        label = '工作区总览'
        rows[label] = pending
        try:
            if (home/'.config/disable-cosmic-icon-fix').exists() or not (home/'.local/bin/cosmic-workspaces').is_file():
                rows[label] = '已停用，使用系统版本'
            elif sp.run(['/usr/bin/python3', '-B', overview, 'status'], capture_output=True, timeout=5).returncode == 0:
                rows[label] = '已校验，保留预览图标与 12px 窗口圆角'
        except (OSError, sp.SubprocessError):
            pass
    resolve = lib/'cosmic-local-build/resolve'
    if resolve.is_file():
        rows['触控板手势'] = pending
        try:
            result = sp.check_output([resolve,'drag'],stderr=sp.DEVNULL,timeout=5,text=True).strip()
            if result:
                stock = Path('/usr/lib/x86_64-linux-gnu/libinput.so.10')
                use_stock = digest(Path(result)/'libinput.so.10')==digest(stock)
                rows['触控板手势'] = ('使用原版 libinput' if use_stock else '使用本地 libinput 手势补丁')+'，保留手势配置'
        except (OSError,sp.SubprocessError):
            pass
    greeter = Path('/usr/local/lib/dam-greeter-us')
    if greeter.exists():
        try:
            if 'probe_layout()' not in (greeter/'build').read_text():
                rows['登录键盘标签'] = '旧维护器，原生检测待管理员安装'
            elif (greeter/'greeter-us').stat().st_size==7 and (greeter/'greeter-us').read_bytes()==b'native\n':
                rows['登录键盘标签'] = '已记录原生支持'
            else:
                rows['登录键盘标签'] = '重建前测试 US 标签'
        except OSError:
            rows['登录键盘标签'] = pending
    if (lib/'desktop-repair/warp-build').exists():
        rows['Warp 圆角'] = '保留外观定制，暂不自动停用'
    return rows
