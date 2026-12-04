#!/usr/bin/env python3
"""Dock the Noctalia bar while Umbriel has a maximized window."""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
from tempfile import NamedTemporaryFile


RELOAD = ("noctalia", "msg", "config-reload")
DOCKED_CONFIG = """[bar.default]
margin_edge = 0
margin_ends = 0
radius = 0
radius_top_left = 0
radius_top_right = 0
radius_bottom_left = 0
radius_bottom_right = 0
shadow = false
contact_shadow = false
"""


def update_override(path, docked):
    if path.exists() == docked:
        return False
    if not docked:
        path.unlink(missing_ok=True)
        return True

    with NamedTemporaryFile(mode="w", dir=path.parent, prefix=".maximized-bar-", delete=False) as staging:
        temporary = Path(staging.name)
        try:
            staging.write(DOCKED_CONFIG)
            staging.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return True


def stop(_signal, _frame):
    raise SystemExit(0)


def main():
    config_home = os.environ.get("NOCTALIA_CONFIG_HOME") or os.environ.get("XDG_CONFIG_HOME")
    config_dir = (Path(config_home) if config_home else Path.home() / ".config") / "noctalia"
    override = config_dir / "zz-umbriel-maximized-bar-state.toml"
    signal.signal(signal.SIGTERM, stop)

    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.connect(os.environ["UMBRIEL_SOCKET"])
            connection.sendall(b'{"cmd":"subscribe","events":["windows"]}\n')
            with connection.makefile("r", encoding="utf-8") as events:
                for line in events:
                    snapshot = json.loads(line)
                    if snapshot.get("event") != "windows":
                        continue
                    docked = any(
                        window.get("maximized") and not window.get("minimized") and not window.get("fullscreen")
                        for window in snapshot["data"]
                    )
                    if update_override(override, docked):
                        subprocess.run(RELOAD, check=True, timeout=5)
        raise ConnectionError("Umbriel closed its window event stream")
    finally:
        if update_override(override, False):
            subprocess.run(RELOAD, timeout=5)


if __name__ == "__main__":
    main()
