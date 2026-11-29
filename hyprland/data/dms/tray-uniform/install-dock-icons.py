#!/usr/bin/env python3
"""Build the Dock assets from a locally installed Colloid-Catppuccin theme."""

import argparse
import os
import shutil
import tempfile
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET


SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def tag(name):
    return f"{{{SVG}}}{name}"


def light_edge(canvas=64):
    scale = canvas / 64
    coordinates = dict(x=4.8, y=4.769, width=54.402, height=54.402, rx=12.202, ry=12.202)
    return ET.Element(tag("rect"), {
        **{key: f"{value * scale:.6g}" for key, value in coordinates.items()},
        "fill": "none", "stroke": "#95a097",
        "stroke-width": f"{.9 * scale:.6g}", "stroke-opacity": ".5",
    })


def canvas():
    return ET.Element(tag("svg"), width="64", height="64", viewBox="0 0 64 64")


def centered_art(icon, scale):
    return ET.SubElement(icon, tag("g"), transform=f"translate(32 32) scale({scale}) translate(-32 -32)")


def build_icons(source, target):
    apps = source / "apps/scalable"
    places = source / "places/scalable"
    chrome = ET.parse(apps / "google-chrome.svg").getroot()
    shadow = chrome.find(tag("image"))
    plate = chrome.find(tag("rect"))
    if shadow is None or plate is None or plate.get("width") != "56.002":
        raise ValueError("the installed Colloid Chrome icon has a different plate")

    launcher = canvas()
    launcher.extend((deepcopy(shadow), deepcopy(plate)))
    dots = ET.SubElement(launcher, tag("g"), fill="#414943")
    for y in ("21", "32", "43"):
        for x in ("21", "32", "43"):
            ET.SubElement(dots, tag("circle"), cx=x, cy=y, r="3.1")
    launcher.append(light_edge())

    edge = canvas()
    edge.append(light_edge())
    icons = {"colloid-applications-nine-dots": launcher, "colloid-dock-white-edge": edge}
    for state, name in (("empty", "user-trash"), ("full", "user-trash-full")):
        icon = canvas()
        icon.extend((deepcopy(shadow), deepcopy(plate)))
        icon[1].set("fill", "#dce5df")
        centered_art(icon, 0.67).extend(ET.parse(places / f"{name}.svg").getroot())
        icons[f"colloid-dock-trash-{state}"] = icon

    warp = ET.parse(apps / "dev.warp.Warp.svg").getroot()
    warp_plate = warp.find(tag("rect"))
    warp_mark = warp.find(tag("g"))
    if warp_plate is None or warp_mark is None:
        raise ValueError("the installed Colloid Warp icon has a different structure")
    warp_plate.set("fill", "#6e7472")
    warp.remove(warp_mark)
    centered_art(warp, 0.86).append(warp_mark)
    icons["dev.warp.Warp"] = warp

    for name, stock in (
        ("chatgpt", "chatgpt"), ("google-chrome", "google-chrome"),
        ("preferences-system", "preferences-system"), ("dev.duxlabs.files", "Insight-FileManager"),
    ):
        icon = ET.parse(apps / f"{stock}.svg").getroot()
        _, _, width, height = map(float, icon.get("viewBox", "0 0 64 64").split())
        if width != height:
            raise ValueError(f"the installed Colloid {stock} icon has a non-square viewBox")
        icon.append(light_edge(width))
        icons[name] = icon

    aliases = {
        "co.hyprlab.Hylki": "internet-mail",
        "kbd-layout-viewer5": "preferences-desktop-keyboard-shortcuts",
    }

    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dock-icons-", dir=target) as temporary:
        staging = Path(temporary)
        for name, icon in icons.items():
            ET.ElementTree(icon).write(staging / f"{name}.svg", encoding="utf-8", xml_declaration=True)
        for name, stock in aliases.items():
            shutil.copyfile(apps / f"{stock}.svg", staging / f"{name}.svg")
        for path in staging.iterdir():
            path.replace(target / path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-theme", type=Path, default=Path("/usr/share/icons/Colloid-Catppuccin"))
    data_home = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    parser.add_argument("--data-home", type=Path, default=Path(data_home))
    args = parser.parse_args()
    source = args.source_theme.resolve()
    theme = args.data_home.absolute() / "icons" / "Colloid-Catppuccin-Uniform"
    target = theme / "apps/scalable"
    if source == theme.resolve():
        parser.error("--source-theme must name the base theme")
    build_icons(source, target)
    index = theme / "index.theme"
    if not index.exists():
        index.write_text(f"""[Icon Theme]
Name=Colloid Catppuccin Uniform
Comment=Colloid Catppuccin with matching icons for additional applications
Inherits={source.name}
Directories=apps/scalable
Example=folder

[apps/scalable]
Size=64
MinSize=16
MaxSize=512
Type=Scalable
Context=Applications
""", encoding="utf-8")
    print(target / "colloid-applications-nine-dots.svg")


if __name__ == "__main__":
    main()
