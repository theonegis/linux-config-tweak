#!/usr/bin/python3
"""Keep only the active IM name per open app. Named input contexts are handled by Fcitx."""
import os, subprocess, dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
im=dbus.Interface(bus.get_object('org.fcitx.Fcitx5','/controller',introspect=False),'org.fcitx.Fcitx.Controller1')
windows={}
saved={}
active=None
pending=True
timer=None
def change(key,status,app):
    global active,pending
    old=windows.get(key)
    if status=='0':
        windows.pop(key,None)
    else:
        windows[key]=app
    if old and old not in windows.values():
        saved.pop(old,None)
    if status=='2':
        if key!=active or app!=old:
            active=key
            pending=True
            schedule(70)
    elif active==key:
        active=None
        pending=True

def sync():
    global pending,timer
    timer=None
    app=windows.get(active)
    if not app: return False
    try:
        focus=next((l for l in im.DebugInfo(timeout=1).splitlines() if ' focus:1' in l),'')
        if 'program: frontend:wayland_v2 ' not in focus: return False
        now=str(im.CurrentInputMethod(timeout=1))
        if now not in ('keyboard-us','wowtype'): return False
        if pending:
            wanted=saved.get(app,'keyboard-us')
            if now!=wanted: im.SetCurrentIM(wanted,timeout=1)
            pending=False
        else:
            saved[app]=now
    except dbus.DBusException:
        pending=True
    return False

def schedule(delay):
    global timer
    if timer: GLib.source_remove(timer)
    timer=GLib.timeout_add(delay,sync)

def on_icon(*args):
    if active and not timer: schedule(15)

def read(fd,flags):
    global buf
    data=os.read(fd,65536)
    if not data: loop.quit();return False
    buf+=data
    while b'\n' in buf:
        line,buf=buf.split(b'\n',1)
        parts=line.decode('utf-8','replace').split(' ',2)
        if len(parts)==3: change(*parts)
    return True
if __name__=='__main__':
    buf=b''
    loop=GLib.MainLoop()
    bus.add_signal_receiver(on_icon,signal_name='NewIcon',dbus_interface='org.kde.StatusNotifierItem',path='/StatusNotifierItem')
    proc=subprocess.Popen([os.path.join(os.path.dirname(__file__),'focus')],stdout=subprocess.PIPE)
    GLib.io_add_watch(proc.stdout.fileno(),GLib.IO_IN|GLib.IO_HUP,read)
    loop.run()
    raise SystemExit(1)
