#!/usr/bin/python3
"""Remember anonymous Wayland input contexts by COSMIC app id."""
import logging
import os
from pathlib import Path
import subprocess


class Memory:
    def __init__(self):
        self.windows = {}
        self.saved = {}
        self.active = None
        self.pending = True

    def change(self, key, status, app):
        old = self.windows.get(key)
        if status == '0':
            self.windows.pop(key, None)
        else:
            self.windows[key] = app
        if old and old not in self.windows.values():
            self.saved.pop(old, None)
        if status == '2':
            if key == self.active and old == app:
                return False
            self.active = key
        elif key == self.active:
            self.active = None
        else:
            return False
        self.pending = True
        return True

    def sync(self, im):
        app = self.windows.get(self.active)
        if not app:
            return
        # A window can be active long before an input field gets focus.
        # Never save Fcitx's unfocused fallback as the app's selection.
        focused = [line for line in im.DebugInfo(timeout=1).splitlines() if ' focus:1' in line]
        if len(focused) != 1 or ' program: frontend:wayland_v2 ' not in focused[0]:
            self.pending = True
            return
        now = str(im.CurrentInputMethod(timeout=1))
        if now not in ('keyboard-us', 'wowtype'):
            return
        if self.pending:
            wanted = self.saved.get(app, 'keyboard-us')
            if now != wanted:
                im.SetCurrentIM(wanted, timeout=1)
                if str(im.CurrentInputMethod(timeout=1)) != wanted:
                    return
            logging.info('%s app=%r im=%s', 'restore' if app in self.saved else 'default', app, wanted)
            self.saved[app] = wanted
            self.pending = False
        elif self.saved.get(app) != now:
            self.saved[app] = now
            logging.info('save app=%r im=%s', app, now)


def main():
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    logging.basicConfig(level=logging.INFO, format='%(message)s')
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    im = dbus.Interface(bus.get_object('org.fcitx.Fcitx5', '/controller', introspect=False),
                        'org.fcitx.Fcitx.Controller1')
    memory = Memory()
    loop = GLib.MainLoop()
    timer = None
    buf = b''
    failures = 0
    retries = 0

    def schedule(delay):
        nonlocal timer
        if timer:
            GLib.source_remove(timer)
        timer = GLib.timeout_add(delay, sync)

    def sync():
        nonlocal timer, failures, retries
        timer = None
        if not memory.active:
            return False
        try:
            memory.sync(im)
            if not memory.pending:
                retries = 0
            failures = 0
        except dbus.DBusException as exc:
            memory.pending = True
            failures += 1
            if failures == 1:
                logging.warning('Fcitx unavailable: %s', exc.get_dbus_name())
        # NewIcon is optional. Retry late focus quickly, then keep sampling
        # even when no tray is running or an icon change was coalesced.
        if failures:
            schedule(1500)
        elif memory.pending and retries:
            retries -= 1
            schedule(70)
        else:
            schedule(400)
        return False

    def on_icon(*args):
        if memory.active and not retries:
            schedule(15)

    def read(fd, flags):
        nonlocal buf, retries
        data = os.read(fd, 65536)
        if not data:
            loop.quit()
            return False
        buf += data
        while b'\n' in buf:
            line, buf = buf.split(b'\n', 1)
            parts = line.decode('utf-8', 'replace').split(' ', 2)
            if len(parts) == 3 and memory.change(*parts):
                retries = 6
                schedule(50)
        return True

    bus.add_signal_receiver(on_icon, signal_name='NewIcon',
                            dbus_interface='org.kde.StatusNotifierItem', path='/StatusNotifierItem')
    proc = subprocess.Popen([Path(__file__).with_name('focus')], stdout=subprocess.PIPE)
    GLib.io_add_watch(proc.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP, read)
    loop.run()
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
