#!/usr/bin/env python3
"""Report the selected Fcitx engine and WowType's mode to the tray delegate."""

import json
import time

import dbus


def query(bus, service, path, interface, method):
    try:
        return str(bus.call_blocking(service, path, interface, method, "", (), timeout=0.4))
    except dbus.DBusException:
        return None


def watch():
    bus = dbus.SessionBus()
    last_method = ""
    last_report = None

    while True:
        method = query(bus, "org.fcitx.Fcitx5", "/controller", "org.fcitx.Fcitx.Controller1", "CurrentInputMethod")
        if method is None:
            last_method = ""
        elif method:
            # No focused text field yields an empty reply. Keep the last selected engine.
            last_method = method

        mode = ""
        if method is not None and last_method in ("", "wowtype"):
            mode = query(bus, "org.wowtype.Input", "/org/wowtype/Input", "org.wowtype.Input1", "Mode") or ""
        report = (last_method, mode)
        if report != last_report:
            print(json.dumps(report), flush=True)
            last_report = report
        time.sleep(0.2)


if __name__ == "__main__":
    watch()
