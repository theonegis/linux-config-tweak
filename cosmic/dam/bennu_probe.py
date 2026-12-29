"""Exercise Bennu or COSMIC Terminal on a private display. Never join the user's session."""
import ctypes as c
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import tempfile
import time


def probe(binary, mode='bennu'):
    tools = Path.home()/'.local/lib/cosmic-auto-build/probe-tools'
    with tempfile.TemporaryDirectory(prefix='dam-bennu-', dir='/tmp') as home:
        runtime = Path(home)/'run'
        runtime.mkdir(mode=0o700)
        # Start from an empty environment: no inherited Wayland, D-Bus or X11 handles.
        env = dict(PATH=f'/usr/bin:/bin:{tools}', HOME=home, LC_ALL='C.UTF-8',
                   XDG_RUNTIME_DIR=str(runtime), XDG_SESSION_TYPE='wayland',
                   XDG_CURRENT_DESKTOP='COSMIC', COSMIC_BACKEND='winit',
                   LIBGL_ALWAYS_SOFTWARE='1', GIO_USE_VFS='local', GTK_A11Y='none')
        software = '/usr/share/vulkan/icd.d/lvp_icd.json'
        if Path(software).is_file():
            env['VK_DRIVER_FILES'] = software
        cmd = ['xvfb-run','-a','-s','-screen 0 1280x800x24','dbus-run-session','--',
               sys.executable,'-IB',str(Path(__file__).resolve()),str(binary),home,mode]
        try:
            with sp.Popen(cmd, env=env, cwd=home, start_new_session=True,
                          stdout=sp.DEVNULL, stderr=sp.DEVNULL) as proc:
                try:
                    proc.wait(timeout=40)
                except sp.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    return 'unknown'
                # D-Bus activated services may write their own diagnostics to stdout.
                if proc.returncode == 0:
                    result = (runtime/'probe-result').read_bytes()
                    if result in (b'pass', b'fail'):
                        return result.decode()
        except OSError:
            pass
        return 'unknown'


def focus():
    # Focus the private compositor's X window. Bennu itself uses its Wayland socket.
    tree = sp.check_output(['xwininfo','-root','-tree'], text=True)
    window = int(next(line.split()[0] for line in tree.splitlines() if '"cosmic-comp"' in line), 16)
    x = c.CDLL('libX11.so.6')
    xt = c.CDLL('libXtst.so.6')
    x.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x.XOpenDisplay(None))
    if not display:
        return 'unknown'
    x.XSetInputFocus(display,window,2,0)
    x.XSync(display,0)
    time.sleep(.3)

    return x,xt,display


def exercise(folder):
    x,xt,display = focus()

    def ctrl(key):
        for symbol,down in [(0xffe3,1),(ord(key),1),(ord(key),0),(0xffe3,0)]:
            xt.XTestFakeKeyEvent(display,x.XKeysymToKeycode(display,symbol),down,0)
            x.XSync(display,0)
            time.sleep(.05)
        time.sleep(.2)

    def visible():
        sp.run(['wl-copy','--clear'],check=True,timeout=3)
        ctrl('a')
        ctrl('c')
        paths = sp.check_output(['wl-paste','--type','text/uri-list'],text=True,timeout=3)
        return set(paths.splitlines())

    all_paths = {p.as_uri() for p in folder.iterdir()}
    ordinary = {p.as_uri() for p in folder.iterdir() if not p.name.startswith('.')}
    first = visible()
    ctrl('h')
    time.sleep(.6)
    if visible() != all_paths:
        return 'unknown'
    ctrl('h')
    time.sleep(.6)
    if visible() != first:
        return 'unknown'
    # Editor-style atomic save: the previous names must reappear without reopening.
    replacement = folder.parent/'new-list'
    replacement.write_text('Visible\n')
    replacement.replace(folder/'.hidden')
    time.sleep(1)
    changed = visible()
    if first == ordinary and changed == ordinary:
        return 'fail'
    if (first == {(folder/'Visible').as_uri(), (folder/'Public2').as_uri()}
            and changed == ordinary - {(folder/'Visible').as_uri()}):
        return 'pass'
    return 'unknown'


def terminal(binary, home, env, processes):
    # The XTest pointer only targets the private, fixed-size Xvfb display.
    env.update(WAYLAND_DEBUG='client', SHELL='/bin/sh')
    im = home/'fcitx.log'
    log = home/'term.log'
    with im.open('wb') as a, log.open('wb') as b:
        fcitx = sp.Popen(['/usr/bin/fcitx5','-D'], env=env, stdout=sp.DEVNULL, stderr=a)
        processes.append(fcitx)
        time.sleep(1)
        term = sp.Popen([binary], env=env, stdout=sp.DEVNULL, stderr=b)
        processes.append(term)
        time.sleep(4)
        x,xt,display = focus()

        def shells():
            children = set()
            for file in Path(f'/proc/{term.pid}/task').glob('*/children'):
                try:
                    children.update(file.read_text().split())
                except FileNotFoundError:
                    continue
            return {pid for pid in children if Path('/proc',pid,'exe').resolve() == Path('/bin/sh').resolve()}

        def click(xp,yp):
            xt.XTestFakeMotionEvent(display,-1,xp,yp,0)
            x.XSync(display,0)
            time.sleep(.25)
            for down in (1,0):
                xt.XTestFakeButtonEvent(display,1,down,0)
                x.XSync(display,0)
                time.sleep(.12)
            time.sleep(.65)

        initial = shells()
        if len(initial)!=1 or b'.grab_keyboard(' not in im.read_bytes().split(b'.deactivate()')[-1]:
            return 'unknown'
        start = log.stat().st_size
        click(158,40)  # File
        trace = log.read_bytes()[start:]
        if b'.button(' not in trace or shells()!=initial:
            return 'unknown'
        if b'.get_popup(' in trace and b'.popup_done()' in trace:
            return 'fail'
        click(191,76)  # New tab
        after = shells()
        if fcitx.poll() is None and term.poll() is None and len(after)==2 and initial < after:
            return 'pass'
        return 'unknown'


def isolated(binary, home, mode):
    runtime = home/'run'
    if not (home == Path.home() == Path.cwd() and home.parent == Path('/tmp')
            and home.name.startswith('dam-bennu-') and str(runtime) == os.environ['XDG_RUNTIME_DIR']
            and re.fullmatch(r':\d+',os.environ['DISPLAY']) and not os.environ.get('WAYLAND_DISPLAY')):
        return 'unknown'
    folder = home/'Samples'
    folder.mkdir()
    for name in ['Public','Public2','中文 目录','Visible','.dot']:
        (folder/name).mkdir()
    (folder/'note.txt').touch()
    (folder/'.hidden').write_text('Public\n中文 目录\nnote.txt\n')
    processes = []
    try:
        processes.append(sp.Popen(['/usr/bin/cosmic-comp','--no-xwayland'], stdout=sp.DEVNULL))
        time.sleep(2)
        socket, = [p for p in runtime.glob('wayland-*') if p.is_socket()]
        os.environ['WAYLAND_DISPLAY'] = socket.name
        env = dict(os.environ)
        del env['DISPLAY']
        if mode=='terminal':
            return terminal(binary,home,env,processes)
        processes.append(sp.Popen([binary,folder], env=env, stdout=sp.DEVNULL))
        time.sleep(4)
        return exercise(folder)
    finally:
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=2)
            except sp.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    result = isolated(Path(sys.argv[1]), Path(sys.argv[2]),sys.argv[3])
    if result in ('pass', 'fail'):
        (Path.home()/'run/probe-result').write_text(result)
