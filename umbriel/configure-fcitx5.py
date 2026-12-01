#!/usr/bin/env python3
"""Configure the active Fcitx5 group without replacing the user's profile."""

import dbus


def main():
    bus = dbus.SessionBus()
    controller = dbus.Interface(
        bus.get_object("org.fcitx.Fcitx5", "/controller"),
        "org.fcitx.Fcitx.Controller1",
    )
    group = controller.CurrentInputMethodGroup()
    layout, methods = controller.InputMethodGroupInfo(group)
    overrides = dict(methods)
    wanted = [(name, overrides.get(name, "")) for name in ("keyboard-us", "wowtype")]
    if layout != "us" or list(methods) != wanted:
        controller.SetInputMethodGroupInfo(group, "us", wanted)

    uri = "fcitx://config/global"
    config, _ = controller.GetConfig(uri)
    hotkey = config["Hotkey"]
    hotkey["AltTriggerKeys"] = dbus.String("", variant_level=1)
    triggers = list(hotkey["TriggerKeys"].values()) if hotkey["TriggerKeys"] else []
    if "Control+space" not in triggers:
        hotkey["TriggerKeys"] = dbus.Dictionary(
            {str(index): key for index, key in enumerate(["Control+space", *triggers])},
            signature="sv",
            variant_level=1,
        )

    behavior = config["Behavior"]
    behavior["ShowInputMethodInformation"] = dbus.String("True", variant_level=1)
    behavior["ShowFirstInputMethodInformation"] = dbus.String("True", variant_level=1)
    controller.SetConfig(uri, config)
    controller.Save()


if __name__ == "__main__":
    main()
