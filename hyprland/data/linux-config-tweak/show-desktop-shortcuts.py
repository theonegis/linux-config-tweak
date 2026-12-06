"""Display the configured desktop's custom keyboard shortcuts."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk


TITLE = "自定义快捷键"
MODIFIERS = ((64, "Super"), (4, "Ctrl"), (8, "Alt"), (1, "Shift"))
MODIFIER_NAMES = {
    "ctrl": "Ctrl", "control": "Ctrl", "shift": "Shift", "alt": "Alt",
    "super": "Super", "logo": "Super", "win": "Super",
}
KEY_NAMES = {
    "slash": "slash", "/": "slash", "tab": "Tab", "return": "Return", "space": "space",
    "left": "Left", "right": "Right", "up": "Up", "down": "Down", "print": "Print",
    "escape": "Escape", "page_up": "Page_Up", "page_down": "Page_Down",
}
UMBRIEL_ACTIONS = {
    "overview-toggle": "Workspace overview",
    "window-center": "Center window",
    "window-toggle-floating": "Toggle window floating",
    "window-toggle-maximize": "Maximize or restore window",
    "window-close": "Close window",
    "window-minimize": "Minimize window to dock",
    "window-move-by -48 0": "Move floating window left",
    "window-move-by 48 0": "Move floating window right",
    "window-move-by 0 -48": "Move floating window up",
    "window-move-by 0 48": "Move floating window down",
    "workspace-toggle-show-desktop": "Show desktop or restore windows",
    "workspace-set-layout stacking": "Switch workspace to floating",
    "workspace-set-layout scrolling": "Switch workspace to scrolling",
    "workspace-previous": "Switch to previous workspace",
    "workspace-next": "Switch to next workspace",
    "column-toggle-tabbed": "Toggle window group",
    "column-center": "Center scrolling column",
    "layout-toggle-split": "Toggle tiled split",
    "spawn noctalia msg screenshot-region": "Screenshot: select region",
    "spawn noctalia msg screenshot-fullscreen": "Screenshot: full screen",
    "spawn noctalia msg screenshot-window": "Screenshot: focused window",
    "spawn noctalia msg panel-toggle launcher": "Spotlight search",
    "spawn noctalia msg settings-toggle": "Noctalia Settings",
    "spawn noctalia msg window-switcher hold": "Next window",
    "spawn noctalia msg window-switcher hold reverse": "Previous window",
    "spawn gtk-launch dev.warp.Warp": "Open Warp",
    "spawn kitty": "Open Kitty",
    "spawn luciole": "Open Luciole",
    "spawn google-chrome-stable": "Open Google Chrome",
    "spawn google-chrome": "Open Google Chrome",
    "spawn gtk-launch chatgpt": "Open ChatGPT",
    "spawn code": "Open VS Code",
}


def accelerator(modifiers, key):
    prefix = "".join(f"<{modifier}>" for modifier in modifiers)
    valid, keyval, mask = Gtk.accelerator_parse(prefix + KEY_NAMES.get(key.lower(), key))
    return Gtk.accelerator_name(keyval, mask) if valid else None


def hyprland_shortcuts():
    bindings = json.loads(subprocess.check_output(["hyprctl", "-j", "binds"]))
    for binding in bindings:
        key, description = binding["key"], binding["description"]
        # Dux's generated bindings carry no keyboard descriptions.
        if not key or not description or binding["mouse"] or binding["submap"]:
            continue
        modifiers = [name for mask, name in MODIFIERS if binding["modmask"] & mask]
        accel = accelerator(modifiers, key)
        if accel:
            yield accel, description


def umbriel_bindings(path):
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    mod_key = config.get("general", {}).get("mod_key", "Super").lower()
    modifier_names = {**MODIFIER_NAMES, "mod": MODIFIER_NAMES.get(mod_key, "Super")}
    for name, binding in config.get("keybinds", {}).items():
        if name.startswith("submap["):
            continue
        *modifiers, key = name.split("+")
        accel = accelerator([modifier_names[mod.lower()] for mod in modifiers], key)
        if accel:
            if isinstance(binding, str):
                yield accel, (binding, None)
            else:
                yield accel, (binding.get("action"), binding.get("release"))


def umbriel_description(action):
    if action in UMBRIEL_ACTIONS:
        return UMBRIEL_ACTIONS[action]
    for script, label in (
        ("show-desktop-shortcuts.py", "Show custom shortcuts"),
        ("quit-app.py", "Quit focused app"),
        ("swap-window.py", "Swap window"),
    ):
        if action.startswith("spawn ") and script in action:
            return label
    return action


def umbriel_shortcuts(config, defaults):
    preset_actions = dict(umbriel_bindings(defaults))
    for accel, actions in umbriel_bindings(config):
        if actions != preset_actions.get(accel):
            action = actions[0] or actions[1]
            if action:
                yield accel, umbriel_description(action)


def activate(app, backend):
    if app.get_windows():
        app.get_windows()[0].close()
        return

    if backend == "hyprland":
        shortcuts = hyprland_shortcuts()
    else:
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        shortcuts = umbriel_shortcuts(
            config_home / "umbriel/config.toml", Path("/usr/share/umbriel/config.toml")
        )

    dialog = Adw.ShortcutsDialog.new()
    dialog.set_title(TITLE)
    section = Adw.ShortcutsSection.new(None)
    for accel, description in sorted(set(shortcuts), key=lambda item: (item[1], item[0])):
        section.add(Adw.ShortcutsItem.new(description, accel))
    dialog.add(section)
    dialog.present(None)
    dialog.get_root().set_application(app)


if __name__ == "__main__":
    backend = sys.argv[1]
    app_id = f"io.github.theonegis.DesktopShortcuts.{backend.capitalize()}"
    GLib.set_prgname(app_id)
    app = Adw.Application(application_id=app_id)
    app.connect("activate", activate, backend)
    sys.exit(app.run([sys.argv[0]]))
