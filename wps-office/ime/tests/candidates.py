"""Exercise the private Fcitx 4 connection and candidate window in Xvfb only."""
import ctypes as c
import os
import re
import subprocess
import time
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

assert os.environ["HOME"].startswith('/tmp/wps-candidates-')
DBusGMainLoop(set_as_default=True)
bus = dbus.SessionBus()
dest = 'org.fcitx.Fcitx-' + os.environ['DISPLAY'].split(':')[1].split('.')[0]
manager = dbus.Interface(bus.get_object(dest, '/inputmethod'), 'org.fcitx.Fcitx.InputMethod')
commits = []


def context(app):
    ic_id, *_ = manager.CreateICv3(app, os.getpid())
    ic = dbus.Interface(bus.get_object(dest, '/inputcontext_' + str(ic_id)),
                        'org.fcitx.Fcitx.InputContext')
    ic.connect_to_signal('CommitString', commits.append)
    ic.FocusIn()
    ic.EnableIC()
    ic.SetCursorRect(100, 200, 2, 28)
    subprocess.run(['fcitx5-remote', '-s', 'wowtype'], check=True)
    time.sleep(.3)
    return ic


def enter(keys):
    for ch in keys:
        for kind in (0, 1):
            ic.ProcessKeyEvent(ord(ch), 0, 0, kind, 1)
    wait()


def wait():
    time.sleep(.25)
    while GLib.MainContext.default().iteration(False):
        pass


def panel(visible):
    info = subprocess.check_output(['xwininfo', '-name', 'WowType WPS'], text=True, timeout=3)
    assert ('Map State: IsViewable' in info) == visible, info
    if visible:
        return [int(re.search(rf'{key}:\s+(\d+)', info)[1]) for key in
                ('Absolute upper-left X', 'Absolute upper-left Y', 'Width', 'Height')]


x, xt = c.CDLL('libX11.so.6'), c.CDLL('libXtst.so.6')
x.XOpenDisplay.restype = c.c_void_p
display = c.c_void_p(x.XOpenDisplay(None))


def click(a, b):
    xt.XTestFakeMotionEvent(display, 0, a, b, 0)
    for k in (1, 0):
        xt.XTestFakeButtonEvent(display, 1, k, 0)
    x.XSync(display, 0)
    wait()


ic = context('wps')
enter('wo')
left, top, width, height = panel(True)
assert width > 500 and height > 125
click(left + width - 32, top + 108)
left, top, width, height = panel(True)
click(left + 145, top + 108)
assert len(commits) == 1 and commits[0], commits
panel(False)
enter('shanghai ')
assert commits[-1] == '上海', commits
panel(False)
ic.SetCursorRect(1435, 875, 2, 24)
enter('wo')
left, top, width, height = panel(True)
assert left + width <= 1440 and top + height < 875
ic.FocusOut()
wait()
panel(False)
ic = context('not-wps')
enter('wo')
panel(False)
print('OK: WPS candidates, click, keyboard, screen bounds, focus changes and non-WPS client')
