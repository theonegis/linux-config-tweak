"""Show Hyprland's described keyboard shortcuts in the Dux cheatsheet."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


MODIFIERS = ((64, "Super"), (4, "Ctrl"), (8, "Alt"), (1, "Shift"))
KEY_NAMES = {"slash": "/", "return": "Enter", "space": "Space"}
PROVIDER = "desktop-shortcuts"


def main():
    bindings = json.loads(subprocess.check_output(["hyprctl", "-j", "binds"]))
    shortcuts = []
    for binding in bindings:
        key = binding["key"]
        description = binding["description"]
        if not key or not description or binding["mouse"] or binding["submap"]:
            continue

        modifiers = [name for mask, name in MODIFIERS if binding["modmask"] & mask]
        display_key = KEY_NAMES.get(key.lower(), key.capitalize())
        shortcuts.append({"key": "+".join([*modifiers, display_key]), "desc": description})

    shortcuts.sort(key=lambda shortcut: shortcut["key"])
    cheatsheet = {
        "title": "自定义快捷键",
        "provider": PROVIDER,
        "binds": {"Hyprland": shortcuts},
    }
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    directory = config_home / "dms" / "cheatsheets"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        temporary = Path(scratch) / f"{PROVIDER}.json"
        temporary.write_text(json.dumps(cheatsheet, ensure_ascii=False), encoding="utf-8")
        temporary.replace(directory / temporary.name)

    subprocess.run(["dms", "ipc", "call", "keybinds", "toggle", PROVIDER], check=True)


if __name__ == "__main__":
    main()
