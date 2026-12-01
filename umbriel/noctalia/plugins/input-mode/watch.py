#!/usr/bin/env python3
"""Publish Fcitx5 and WowType input states for the Noctalia widget."""

import time

import dbus


def query(bus, service, path, interface, method):
    try:
        return str(bus.call_blocking(service, path, interface, method, "", (), timeout=0.4))
    except dbus.DBusException:
        return None


def watch():
    bus = dbus.SessionBus()
    method = ""
    previous_label = None

    while True:
        current = query(
            bus, "org.fcitx.Fcitx5", "/controller", "org.fcitx.Fcitx.Controller1", "CurrentInputMethod"
        )
        # An empty reply between focused text fields is normal. A failed call
        # clears the cached engine so a stopped Fcitx does not leave a stale label.
        if current is None:
            method = ""
        elif current:
            method = current

        label = ""
        if method == "keyboard-us":
            label = "美"
        elif method == "wowtype":
            mode = query(bus, "org.wowtype.Input", "/org/wowtype/Input", "org.wowtype.Input1", "Mode")
            label = {"zh": "中", "en": "英"}.get(mode, "")

        if label != previous_label:
            print(label or "-", flush=True)
            previous_label = label
        time.sleep(0.2)


if __name__ == "__main__":
    watch()
