#!/usr/bin/env python3
"""Build, smoke-test and load native-window-controls for the running Hyprland."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

NAME = "native-window-controls"
SCRIPT = Path(__file__).resolve()
SOURCE = SCRIPT.with_name(f"{NAME}.cpp")
WPS_PROBE = SCRIPT.with_name("wps-xwayland-probe.c")
QT_PROBE = SCRIPT.with_name("qt-wayland-dialog-probe.cpp")
RULES = SCRIPT.parent.parent / "window-controls.lua"
ACTIONS = SCRIPT.parent.parent / "window-actions.lua"
LOG = logging.getLogger(NAME)

NESTED_CONFIG = """
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
hl.config({
    animations = { enabled = false },
    xwayland = { enabled = true, force_zero_scaling = true },
    cursor = { no_warps = true },
    general = { border_size = 2, col = { active_border = "rgb(00ed32)" } },
    decoration = { rounding = 12, shadow = { enabled = true, range = 18 } },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
})
hl.window_rule({ match = { class = ".*" }, float = true })
package.path = os.getenv("XDG_CONFIG_HOME") .. "/hypr/?.lua;" .. package.path
dofile(os.getenv("XDG_CONFIG_HOME") .. "/hypr/window-controls.lua")
"""

# GTK reports the Wayland tiled-edge state it actually received in configure.
FIXTURE = """
from pathlib import Path
import os
import sys
import gi
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

Gtk.init()
main = Gtk.Window(title="nwc-check-main", default_width=360, default_height=220)
main.present()
dialog = Gtk.Window(title="nwc-check-dialog", transient_for=main, modal=True,
                    default_width=180, default_height=100)
if os.environ.get("NWC_CHECK_FRAMED_DIALOG") == "1":
    dialog.set_titlebar(Gtk.HeaderBar(show_title_buttons=True))
dialog.set_child(Gtk.Button(label="Test dialog"))
loop = GLib.MainLoop()
def show():
    dialog.present()
    return False

def check():
    surface = dialog.get_surface()
    tiled = (Gdk.ToplevelState.TILED | Gdk.ToplevelState.LEFT_TILED | Gdk.ToplevelState.RIGHT_TILED
             | Gdk.ToplevelState.TOP_TILED | Gdk.ToplevelState.BOTTOM_TILED)
    if surface and surface.get_mapped() and not surface.get_state() & tiled:
        Path(sys.argv[1]).touch()
    else:
        Path(sys.argv[1]).unlink(missing_ok=True)
    return True

GLib.timeout_add(200, show)
GLib.timeout_add(100, check)
loop.run()
"""


MAXIMIZE_FIXTURE = """
import sys
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

Gtk.init()
windows = {
    "a": Gtk.Window(title="nwc-maximize-a", default_width=320, default_height=180),
    "b": Gtk.Window(title="nwc-maximize-b", default_width=380, default_height=240),
}
for window in windows.values():
    window.set_child(Gtk.Label(label=window.get_title()))
    window.present()

def request(*args):
    name, action = sys.stdin.readline().split()
    if action == "maximize":
        windows[name].maximize()
    else:
        windows[name].unmaximize()
    return True

GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN, request)
GLib.MainLoop().run()
"""


GENIE_FIXTURE = """
import gi
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

Gtk.init()
css = Gtk.CssProvider()
css.load_from_data(b"window.genie-probe { background-color: #f0169c; }")
Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
window = Gtk.Window(title="nwc-genie", default_width=320, default_height=200, decorated=False)
window.add_css_class("genie-probe")
window.present()
GLib.MainLoop().run()
"""


def xdg(name, fallback):
    value = Path(os.environ.get(name) or fallback)
    return value if value.is_absolute() else fallback


def run(*command, env=None, timeout=5):
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise ValueError(f"{Path(command[0]).name} 执行失败（{result.returncode}）\n{details}")
    return result.stdout.strip()


def query(command, env=None, timeout=5):
    return json.loads(run("hyprctl", "-j", command, env=env, timeout=timeout))


def session_build(hyprland):
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not signature or not runtime:
        raise ValueError("请在当前 Hyprland 会话内运行")
    # The startup callback can run before hyprctl serves a complete JSON reply.
    deadline = time.monotonic() + 5
    while True:
        try:
            instance = next((item for item in query("instances", timeout=1) if item["instance"] == signature), None)
            if not instance or not instance.get("wl_socket"):
                raise ValueError("找不到当前会话的 Wayland 套接字")
            socket = Path(runtime) / instance["wl_socket"]
            if not socket.is_socket():
                raise ValueError(f"无法连接当前 Wayland 套接字 {socket}")
            running = query("version", timeout=1)
            break
        except (ValueError, subprocess.TimeoutExpired) as error:
            if time.monotonic() >= deadline:
                raise ValueError(f"等待当前 Hyprland 会话就绪超时：{error}") from error
            time.sleep(0.1)

    installed = json.loads(run(hyprland, "--version-json"))
    build = installed.get("abiHash")
    active_exe = Path("/proc") / str(instance["pid"]) / "exe"
    if (not build or running.get("abiHash") != build or running.get("version") != installed.get("version")
            or not hyprland.samefile(active_exe)):
        raise ValueError("磁盘上的 Hyprland 与当前会话不同，需重新登录后检查")
    return installed, socket


@contextlib.contextmanager
def subprocess_group(command, env, output, interactive=False):
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE if interactive else output,
                               stdin=subprocess.PIPE if interactive else None,
                               stderr=output, text=interactive, start_new_session=True)
    try:
        yield process
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        if interactive:
            process.stdin.close()
            process.stdout.close()


def wait_for(predicate, child, phase):
    end = time.monotonic() + 12
    while time.monotonic() < end and child.poll() is None:
        result = predicate()
        if result:
            return result
        time.sleep(0.15)
    raise ValueError(f"{phase}验证失败或验证超时")


def plugin_loaded(env=None):
    listing = run("hyprctl", "plugin", "list", env=env)
    return re.search(rf"^Plugin {NAME}\b", listing, re.M) is not None


def load_plugin(artifact, env=None):
    response = run("hyprctl", "plugin", "load", artifact, env=env, timeout=10)
    if response != "ok" or not plugin_loaded(env):
        raise ValueError(f"插件加载失败\n{response}")


def wps_frame_pixels(env, window):
    x, y = window["at"]
    width, height = window["size"]
    strips = (
        (f"{x-4},{y+height//2} 24x1", 24, 1, False),
        (f"{x+width-20},{y+height//2} 24x1", 24, 1, True),
        (f"{x+width//2},{y-4} 1x24", 1, 24, False),
        (f"{x+width//2},{y+height-20} 1x24", 1, 24, True),
    )
    for region, w, h, reverse in strips:
        result = subprocess.run(("grim", "-s", "1", "-t", "ppm", "-g", region, "-"),
                                env=env, capture_output=True, check=True, timeout=5)
        header = f"P6\n{w} {h}\n255\n".encode()
        if not result.stdout.startswith(header) or len(result.stdout) != len(header) + 24 * 3:
            raise ValueError("WPS 边框验证收到意外的截图尺寸")
        samples = result.stdout[len(header):]
        pixels = [samples[i:i+3] for i in range(0, len(samples), 3)]
        if reverse:
            pixels.reverse()
        ring = [i for i, (red, green, blue) in enumerate(pixels) if red < 40 and green > 190 and blue < 90]
        # Ten source pixels are removed and the border is drawn just outside the new edge.
        # The strip must contain background, focus ring and window body in that order.
        if not ring or not 10 <= ring[0] <= 14 or not 12 <= ring[-1] <= 15:
            return False
        if len(ring) != ring[-1] - ring[0] + 1:
            return False
        if any(pixel != pixels[0] for pixel in pixels[:ring[0]]):
            return False
        if any(pixel != bytes((64, 200, 240)) for pixel in pixels[ring[-1]+1:]):
            return False
    return True


def declared_frame_pixels(env, window, declared, cropped=False):
    x, y = window["at"]
    width, height = window["size"]
    strips = (
        (f"{x-4},{y+height//2} 32x1", 32, 1, 13, False),
        (f"{x+width-28},{y+height//2} 32x1", 32, 1, 17, True),
        (f"{x+width//2},{y-4} 1x32", 1, 32, 21, False),
        (f"{x+width//2},{y+height-28} 1x32", 1, 32, 25, True),
    )
    for region, w, h, inset, reverse in strips:
        screenshot = subprocess.run(("grim", "-s", "1", "-t", "ppm", "-g", region, "-"),
                                    env=env, capture_output=True, check=True, timeout=5).stdout
        header = f"P6\n{w} {h}\n255\n".encode()
        if not screenshot.startswith(header) or len(screenshot) != len(header) + 32 * 3:
            raise ValueError("XWayland 窗口描边验证收到意外的截图尺寸")
        samples = screenshot[len(header):]
        pixels = [samples[i:i+3] for i in range(0, len(samples), 3)]
        if reverse:
            pixels.reverse()
        ring = [i for i, (red, green, blue) in enumerate(pixels) if red < 40 and green > 190 and blue < 90]
        edge = 4 + (inset if declared else 0)
        if not ring or abs(ring[-1] - (edge - 1)) > 1:
            return False
        if (pixels[7] == bytes((255, 0, 255))) == cropped or pixels[-1] != bytes((64, 200, 240)):
            return False
    return True


def office_frame_corners(env, window):
    x, y = window["at"]
    width, height = window["size"]
    for cx, cy, flip_x, flip_y in (
        (x + 13, y + 21, False, False), (x + width - 17, y + 21, True, False),
        (x + 13, y + height - 25, False, True), (x + width - 17, y + height - 25, True, True),
    ):
        start_x, start_y = cx - (11 if flip_x else 1), cy - (11 if flip_y else 1)
        region = f"{start_x},{start_y} 12x12"
        screenshot = subprocess.check_output(("grim", "-s", "1", "-t", "ppm", "-g", region, "-"),
                                             env=env, timeout=5)
        prefix = b"P6\n12 12\n255\n"
        if not screenshot.startswith(prefix) or len(screenshot) != len(prefix) + 12 * 12 * 3:
            raise ValueError("ONLYOFFICE 圆角验证收到意外的截图尺寸")
        samples = screenshot[len(prefix):]
        pixels = [samples[i:i+3] for i in range(0, len(samples), 3)]
        if bytes((255, 0, 255)) in pixels:
            return False
        outside = (11 if flip_y else 1) * 12 + (11 if flip_x else 1)
        inside = (1 if flip_y else 10) * 12 + (1 if flip_x else 10)
        blue = bytes((64, 200, 240))
        if pixels[outside] == blue or pixels[inside] != blue:
            return False
        if not any(r < 45 and g > 180 and b < 100 for r, g, b in pixels):
            return False
    return True


def dialog_corners(env, window, client_corners):
    x, y = window["at"]
    width, height = window["size"]
    blue = bytes((64, 200, 240))
    prefix = b"P6\n12 12\n255\n"
    for right, bottom in ((False, False), (True, False), (False, True), (True, True)):
        cx = x + width - 12 if right else x
        cy = y + height - 12 if bottom else y
        screenshot = subprocess.check_output(("grim", "-s", "1", "-t", "ppm",
                                              "-g", f"{cx},{cy} 12x12", "-"), env=env, timeout=5)
        if not screenshot.startswith(prefix) or len(screenshot) != len(prefix) + 12 * 12 * 3:
            raise ValueError("XWayland 弹窗圆角验证收到意外的截图尺寸")
        def pixel(inset):
            step = 11 - inset if right else inset
            row = 11 - inset if bottom else inset
            offset = len(prefix) + (12 * row + step) * 3
            return screenshot[offset:offset + 3]

        if pixel(0) == blue or pixel(10) != blue or (pixel(2) == blue) != client_corners:
            return False
    return True


def pointer_command(process, command):
    process.stdin.write(command + "\n")
    process.stdin.flush()
    if not select.select([process.stdout], [], [], 3)[0] or process.stdout.readline() != "ok\n":
        raise ValueError(f"WPS 虚拟鼠标验证失败（{command}）")


def position_test_pointer(process, x, y):
    # Clients bind the pointer after it adds the seat capability. Send a
    # second position so the click carries valid surface coordinates.
    pointer_command(process, f"move {x + 5} {y}")
    time.sleep(0.2)
    pointer_command(process, f"move {x} {y}")


def verify_wps_drag(env, process, window, current_window, fixture, request_log):
    address = window["address"]
    response = run("hyprctl", "eval",
                   f'hl.dispatch(hl.dsp.window.fullscreen({{window="address:{address}", mode="maximized", action="set"}}))',
                   env=env)
    if response != "ok":
        raise ValueError("WPS 最大化验证失败")

    def maximized_window():
        current = current_window()
        return current if current and current["fullscreen"] == 1 else None

    maximized = wait_for(maximized_window, fixture, "WPS 最大化")
    x, y = maximized["at"]
    width = maximized["size"][0]
    title_x, title_y = x + width * 3 // 5, y + 24
    position_test_pointer(process, title_x, title_y)
    pointer_command(process, "button 1")
    if request_log:
        wait_for(lambda: "sent _NET_WM_MOVERESIZE" in request_log.read_text(errors="replace"),
                 fixture, "WPS 标题栏按下时的 X11 移动请求")
    pointer_command(process, f"move {title_x+3} {title_y+2}")
    if not maximized_window():
        raise ValueError("WPS 标题栏未达到拖动阈值就还原了")

    pointer_command(process, f"move {title_x-50} {title_y+80}")

    def restored_window():
        current = current_window()
        if current and current["fullscreen"] == 0 and current["floating"] and current["size"] == window["size"]:
            return current
        return None

    restored = wait_for(restored_window, fixture, "WPS 拖动还原")
    expected_grab_x = (title_x - x) / width * restored["size"][0]
    if (abs(title_x - 50 - restored["at"][0] - expected_grab_x) > 4
            or not 15 <= title_y + 80 - restored["at"][1] <= 35):
        raise ValueError("WPS 还原后标题栏未保持在鼠标抓取位置")

    dx, dy = -37, 42
    pointer_command(process, f"move {title_x-50+dx} {title_y+80+dy}")

    def followed():
        current = restored_window()
        if current and all(abs(b-a-delta) <= 2 for a, b, delta in zip(restored["at"], current["at"], (dx, dy))):
            return current
        return None

    moved = wait_for(followed, fixture, "WPS 还原后跟随鼠标")
    pointer_command(process, "button 0")
    pointer_command(process, f"move {title_x-130} {title_y+175}")
    current = restored_window()
    if not current or current["at"] != moved["at"]:
        raise ValueError("WPS 松开左键后窗口仍在跟随鼠标")


def verify_xwayland(env, nested, monitor, probe, output):
    def display_name():
        display = run("hyprctl", "repl", 'return os.getenv("DISPLAY")', env=env)
        return display if re.fullmatch(r":[0-9]+", display) else None

    if monitor["x"] or monitor["y"] or monitor["scale"] != 1 or monitor["width"] < 800 or monitor["height"] < 480:
        raise ValueError("WPS 验证无法使用当前嵌套输出尺寸")
    env = dict(env, DISPLAY=wait_for(display_name, nested, "XWayland 显示"))
    for mode, radius in (("opaque-dialog", "12"), ("alpha-dialog", "0")):
        with subprocess_group([probe, "window", mode], env, output) as fixture:
            def current_dialog():
                return next((c for c in query("clients", env) if c.get("pid") == fixture.pid
                             and c["title"] == "nwc-popup-probe" and c["mapped"]), None)

            window = wait_for(current_dialog, fixture, f"XWayland {mode}")
            selector = f'address:{window["address"]}'
            actual = run("hyprctl", "getprop", selector, "rounding", env=env)
            if not window["xwayland"] or "app-popup" not in window["tags"] or actual != radius:
                raise ValueError(f"XWayland {mode} 的圆角为 {actual}，应为 {radius}")
            if run("hyprctl", "getprop", selector, "border_size", env=env) != "0":
                raise ValueError(f"XWayland {mode} 仍使用合成器描边")
            wait_for(lambda: dialog_corners(env, window, radius == "0"), fixture, f"XWayland {mode} 四角")
    LOG.info("XWayland 实心和自绘圆角弹窗验证通过")
    for mode in ("no-request", "request"):
        with subprocess_group([probe, "window", mode], env, output) as fixture:
            def current_window():
                return next((c for c in query("clients", env)
                             if c.get("pid") == fixture.pid and c["title"] == "nwc-wps-probe" and c.get("mapped")), None)

            window = wait_for(current_window, fixture, "WPS XWayland 窗口")
            if not window["xwayland"] or not window["floating"] or "app-popup" in window["tags"]:
                raise ValueError("WPS 测试窗口未按 XWayland 浮动主窗口处理")
            if mode == "no-request":
                wait_for(lambda: wps_frame_pixels(env, window), fixture, "WPS 边框裁剪和焦点描边")
            with subprocess_group([probe, "pointer", str(monitor["width"]), str(monitor["height"])],
                                  env, output, interactive=True) as pointer:
                request_log = Path(output.name) if mode == "request" else None
                verify_wps_drag(env, pointer, window, current_window, fixture, request_log)
    LOG.info("WPS XWayland 边框与最大化拖动验证通过")
    for mode in ("undeclared-frame", "declared-frame", "office-frame"):
        declared = mode != "undeclared-frame"
        cropped = mode == "office-frame"
        with subprocess_group([probe, "window", mode], env, output) as fixture:
            def current_window():
                return next((c for c in query("clients", env)
                             if c.get("pid") == fixture.pid and c["title"] == "nwc-frame-probe" and c.get("mapped")), None)

            window = wait_for(current_window, fixture, "XWayland 窗口")
            wait_for(lambda: declared_frame_pixels(env, window, declared, cropped), fixture, f"XWayland {mode} 描边")
            if cropped:
                wait_for(lambda: office_frame_corners(env, window), fixture, "ONLYOFFICE 四角裁切")
    LOG.info("XWayland 客户端声明的非对称边距和无声明窗口验证通过")


def verify_gtk_dialog(env, marker, output, framed=False):
    fixture_env = dict(env, NWC_CHECK_FRAMED_DIALOG="1" if framed else "0")
    if framed:
        fixture_env["GTK_THEME"] = "ZorinBlue-Light"
    marker.unlink(missing_ok=True)
    popup_tag = "app-popup-framed" if framed else "app-popup"
    expected_rounding = "0" if framed else "12"
    with subprocess_group([sys.executable, "-c", FIXTURE, marker], fixture_env, output) as fixture:
        def valid_dialog():
            clients = {client["title"]: client for client in query("clients", env)
                       if client.get("pid") == fixture.pid and client.get("mapped")}
            main = clients.get("nwc-check-main")
            dialog = clients.get("nwc-check-dialog")
            if not (main and dialog and marker.exists()):
                return False
            if not main["floating"] or {"app-popup", "app-popup-framed"}.intersection(main["tags"]):
                return False
            if not dialog["floating"] or dialog["xwayland"] or dialog["fullscreen"] != 0 or popup_tag not in dialog["tags"]:
                return False
            for client, expected in ((main, "12"), (dialog, expected_rounding)):
                if run("hyprctl", "getprop", f'address:{client["address"]}', "rounding", env=env) != expected:
                    return False
            if run("hyprctl", "getprop", f'address:{dialog["address"]}', "border_size", env=env) != "0":
                return False
            return True

        wait_for(valid_dialog, fixture, "自绘圆角的 GTK 对话框" if framed else "GTK 普通窗口与浮动弹窗")
    LOG.info("%s验证通过", "自绘圆角的 GTK 对话框" if framed else "GTK 普通窗口与浮动弹窗")


def verify_qt_dialog(env, monitor, pointer_probe, probe, output, app_id=None):
    qt_env = dict(env, QT_QPA_PLATFORM="wayland", QT_QPA_PLATFORMTHEME="", QT_STYLE_OVERRIDE="Fusion")
    argv = [probe, app_id] if app_id else [probe]
    tag = "app-popup" if app_id else "app-popup-framed"
    with subprocess_group(argv, qt_env, output) as fixture:
        def ready():
            clients = {c['title']: c for c in query("clients", env) if c.get("pid") == fixture.pid and c.get("mapped")}
            main, dialog = clients.get("nwc-qt-main"), clients.get("nwc-qt-dialog")
            if not main or not dialog or dialog["xwayland"] or tag not in dialog["tags"]:
                return None
            if {"app-popup", "app-popup-framed"}.intersection(main["tags"]):
                return None
            selector = f'address:{dialog["address"]}'
            if run("hyprctl", "getprop", selector, "rounding", env=env) != "12":
                return None
            if run("hyprctl", "getprop", selector, "border_size", env=env) != "0":
                return None
            return dialog

        dialog = wait_for(ready, fixture, f"Qt Wayland 对话框（{app_id or probe.name}）")
        x, y = dialog["at"]
        width, height = dialog["size"]
        with subprocess_group([pointer_probe, "pointer", str(monitor["width"]), str(monitor["height"])],
                              env, output, interactive=True) as pointer:
            position_test_pointer(pointer, x + width // 2, y + height // 2)
            pointer_command(pointer, "button 1")
            pointer_command(pointer, "button 0")
            if fixture.wait(timeout=4) != 0:
                raise ValueError("Qt Wayland 对话框关闭按钮验证失败")
    LOG.info("Qt Wayland 对话框（%s）与关闭按钮验证通过", app_id or probe.name)


def verify_maximized_floating_windows(env, output):
    with subprocess_group([sys.executable, "-c", MAXIMIZE_FIXTURE], env, output, interactive=True) as fixture:
        def windows():
            return {c["title"][-1]: c for c in query("clients", env)
                    if c.get("pid") == fixture.pid and c["title"] in ("nwc-maximize-a", "nwc-maximize-b")}

        original = wait_for(lambda: windows() if len(windows()) == 2 else None, fixture, "两个浮动窗口")
        selectors = {n: f'address:{w["address"]}' for n, w in original.items()}

        def dispatch(expression):
            if run("hyprctl", "eval", f"hl.dispatch({expression})", env=env) != "ok":
                raise ValueError("浮动窗口最大化操作失败")

        def focus(name):
            dispatch(f'hl.dsp.focus({{window="{selectors[name]}"}})')
            if query("activewindow", env)["address"] != original[name]["address"]:
                raise ValueError(f"无法聚焦浮动窗口 {name}")

        def set_mode(name, mode, action="set"):
            dispatch(f'hl.dsp.window.fullscreen({{window="{selectors[name]}", mode="{mode}", action="{action}"}})')

        def check_modes(a, b):
            current = windows()
            return current if tuple(current[n]["fullscreen"] for n in "ab") == (a, b) else None

        focus("a")
        set_mode("a", "maximized")
        focus("b")
        set_mode("b", "maximized")
        wait_for(lambda: check_modes(1, 1), fixture, "同一工作区内两个浮动窗口保持最大化")
        focus("a")
        focus("b")
        both = wait_for(lambda: check_modes(1, 1), fixture, "切换后保留最大化")
        if any(both[n]["size"][0] <= original[n]["size"][0] for n in "ab"):
            raise ValueError("最大化窗口仍是原尺寸")

        set_mode("b", "maximized", "unset")
        restored = wait_for(lambda: check_modes(1, 0), fixture, "单独还原浮动窗口")
        if restored["b"]["size"] != original["b"]["size"]:
            raise ValueError("浮动窗口没有还原原尺寸")
        set_mode("b", "fullscreen")
        wait_for(lambda: check_modes(0, 2), fixture, "真正全屏继续独占")
        set_mode("b", "fullscreen", "unset")
        wait_for(lambda: check_modes(0, 0), fixture, "退出真正全屏")

        for name, expected in (("a", (1, 0)), ("b", (1, 1))):
            focus(name)
            fixture.stdin.write(f"{name} maximize\n")
            fixture.stdin.flush()
            wait_for(lambda: check_modes(*expected), fixture, "原生标题栏最大化")
        focus("a")
        fixture.stdin.write("a restore\n")
        fixture.stdin.flush()
        wait_for(lambda: check_modes(0, 1), fixture, "原生标题栏还原")
    LOG.info("两个浮动窗口切换、原生最大化和单独还原验证通过")


def genie_frame_rows(env, region):
    x, y, width, height = region
    screenshot = subprocess.check_output(("grim", "-s", "1", "-t", "ppm", "-g",
                                          f"{x},{y} {width}x{height}", "-"), env=env, timeout=5)
    header = f"P6\n{width} {height}\n255\n".encode()
    if not screenshot.startswith(header) or len(screenshot) != len(header) + width * height * 3:
        raise ValueError("Genie 动画验证收到意外的截图尺寸")

    # Sample horizontal spans of the magenta client at four-pixel intervals.
    rows = []
    for row in range(0, height, 4):
        start = len(header) + row * width * 3
        scanline = screenshot[start:start + width * 3]
        count = sum(red > 80 and blue > 45 and green * 2 < min(red, blue)
                    for red, green, blue in zip(scanline[::12], scanline[1::12], scanline[2::12]))
        rows.append(count)
    return rows


def verify_genie_minimize(env, monitor, output):
    def evaluate(script):
        result = run("hyprctl", "eval", script, env=env)
        if result != "ok":
            raise ValueError(f"Genie 最小化操作失败\n{result}")

    # Exercise the plugin effect by itself, with native workspace and window animations disabled.
    evaluate('''
        hl.animation({ leaf = "windows", enabled = false })
        hl.animation({ leaf = "workspaces", enabled = false })
        hl.animation({ leaf = "fade", enabled = false })
        hl.config({ animations = { enabled = true } })
    ''')
    with subprocess_group([sys.executable, "-c", GENIE_FIXTURE], env, output) as fixture:
        def current_window():
            return next((client for client in query("clients", env) if client.get("pid") == fixture.pid
                         and client["title"] == "nwc-genie" and client["mapped"]), None)

        window = wait_for(current_window, fixture, "Genie 测试窗口")
        address = window["address"]
        selector = f"address:{address}"
        origin = window["workspace"]["id"]
        destination = f"special:minimized-{address}"
        x, y = window["at"]
        source_width, _ = window["size"]
        center = monitor["x"] + monitor["width"] // 2
        left, right = min(x, center - 32), max(x + source_width, center + 32)
        region = (left, y, right - left, monitor["y"] + monitor["height"] - y)

        for attempt in range(3):
            if attempt:
                evaluate(f'hl.dispatch(hl.dsp.window.move({{ window = "{selector}", workspace = "{origin}", follow = false }}))')
            wait_for(lambda: max(genie_frame_rows(env, region)) >= source_width // 5, fixture, "Genie 窗口可见")
            evaluate(f'''
                hl.plugin.native_window_controls.slide_minimize("{address}", "{destination}")
                hl.dispatch(hl.dsp.window.move({{ window = "{selector}", workspace = "{destination}", follow = false }}))
                assert(hl.get_window("{selector}").workspace.addressable_name == "{destination}")
            ''')

            # Catch a visible taper at any point in the animation. A translated
            # rectangle has essentially the same width in both interior rows.
            tapered = False
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                rows = [span for span in genie_frame_rows(env, region) if span]
                if len(rows) >= 12:
                    upper, lower = rows[len(rows) // 4], rows[3 * len(rows) // 4]
                    if upper >= 12 and upper - lower >= upper * 0.20:
                        tapered = True
                        break

            wait_for(lambda: not any(genie_frame_rows(env, region)), fixture, "Genie 动画结束")
            minimized = current_window()
            if not minimized or minimized["workspace"]["name"] != destination:
                raise ValueError("Genie 最小化没有将窗口保存在独立工作区")
            if tapered:
                break
        else:
            raise ValueError("Genie 最小化截图中没有检测到向下收窄的窗口")

        def restored():
            current = current_window()
            return current and current["address"] == address and current["workspace"]["id"] == origin \
                and query("activewindow", env).get("address") == address

        evaluate(f'require("window-actions").activate("{selector}")')
        wait_for(restored, fixture, "按 Dock 窗口地址恢复同一窗口")
        evaluate(f'require("window-actions").minimize(hl.get_window("{selector}"), false)')
        evaluate(f'require("window-actions").activate_minimized_app({json.dumps(window["initialClass"])})')
        wait_for(restored, fixture, "从托盘按应用恢复同一窗口")
    LOG.info("Genie 最小化动画、独立工作区、Dock 和托盘窗口恢复验证通过")


def smoke_test(hyprland, socket, artifact, probe, qt_probes, rules, actions):
    # Keep the private Unix socket path within Linux's sockaddr_un limit.
    with tempfile.TemporaryDirectory(prefix="nwc-", dir="/tmp") as temporary:
        root = Path(temporary)
        config = root / "hyprland.lua"
        config.write_text(NESTED_CONFIG)
        env = os.environ.copy()
        for key in ("HYPRLAND_INSTANCE_SIGNATURE", "DISPLAY", "WAYLAND_SOCKET", "GTK_THEME",
                    "DBUS_SESSION_BUS_ADDRESS", "GDK_SCALE", "XAUTHORITY"):
            env.pop(key, None)
        env.update(XDG_RUNTIME_DIR=temporary, WAYLAND_DISPLAY=str(socket),
                   HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_SD_NOTIFY="1",
                   HYPRLAND_NO_SD_TARGET="1", HYPRLAND_NO_CRASHREPORTER="1",
                   AQ_DRM_DEVICES="/dev/null", GDK_BACKEND="wayland", GSK_RENDERER="cairo",
                   GSETTINGS_BACKEND="memory", GTK_A11Y="none")
        for kind in ("CONFIG", "DATA", "STATE", "CACHE"):
            directory = root / kind.lower()
            directory.mkdir()
            env[f"XDG_{kind}_HOME"] = str(directory)
        rules_path = root / "config/hypr/window-controls.lua"
        rules_path.parent.mkdir()
        rules_path.write_bytes(rules)
        rules_path.with_name(ACTIONS.name).write_bytes(actions)

        def ready():
            try:
                instances = query("instances", env)
            except (ValueError, subprocess.TimeoutExpired):
                return None
            if len(instances) == 1 and instances[0].get("wl_socket"):
                return instances[0]
            return None

        log = root / "nested.log"
        marker = root / "gtk-untiled"
        with log.open("w") as output:
            try:
                with subprocess_group(["dbus-run-session", "--", hyprland, "-c", config], env, output) as nested:
                    instance = wait_for(ready, nested, "嵌套 Hyprland 启动")
                    env.update(HYPRLAND_INSTANCE_SIGNATURE=instance["instance"],
                               WAYLAND_DISPLAY=instance["wl_socket"])
                    monitors = query("monitors", env)
                    if len(monitors) != 1 or not monitors[0]["name"].startswith("WAYLAND-"):
                        raise ValueError("嵌套 Hyprland 没有进入 Wayland 后端")
                    if run("hyprctl", "configerrors", env=env):
                        raise ValueError("嵌套 Hyprland 配置有误")
                    load_plugin(artifact, env)
                    if run("hyprctl", "reload", "config-only", env=env) != "ok" or run("hyprctl", "configerrors", env=env):
                        raise ValueError("嵌套 Hyprland 加载插件后的窗口规则有误")
                    verify_gtk_dialog(env, marker, output)
                    verify_maximized_floating_windows(env, output)
                    if Path("/usr/share/themes/ZorinBlue-Light/gtk-4.0/gtk.css").is_file():
                        verify_gtk_dialog(env, marker, output, framed=True)
                    for qt_probe, excluded_app in qt_probes:
                        verify_qt_dialog(env, monitors[0], probe, qt_probe, output)
                        verify_qt_dialog(env, monitors[0], probe, qt_probe, output, app_id=excluded_app)
                    verify_xwayland(env, nested, monitors[0], probe, output)
                    verify_genie_minimize(env, monitors[0], output)
                    if nested.poll() is not None:
                        raise ValueError("嵌套 Hyprland 在测试期间退出")
            except (OSError, ValueError, subprocess.SubprocessError):
                LOG.error("嵌套会话日志（末尾）\n%s", "\n".join(log.read_text(errors="replace").splitlines()[-14:]))
                raise


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_artifact(hyprland, build, socket, cache, force):
    source = SOURCE.read_bytes()
    probe_source = WPS_PROBE.read_bytes()
    qt_source = QT_PROBE.read_bytes()
    qt_versions = []
    for major in (5, 6):
        modules = (f"Qt{major}Widgets", f"Qt{major}WaylandClient")
        if subprocess.run(["pkg-config", "--exists", *modules], check=False, timeout=5).returncode == 0:
            qt_versions.append((major, run("pkg-config", "--modversion", *modules)))
    rules = RULES.read_bytes()
    actions = ACTIONS.read_bytes()
    key = hashlib.sha256()
    for payload in (json.dumps(build, sort_keys=True).encode(), digest(hyprland).encode(),
                    SCRIPT.read_bytes(), source, probe_source, qt_source, json.dumps(qt_versions).encode(), rules, actions):
        key.update(hashlib.sha256(payload).digest())
    directory = cache / key.hexdigest()
    directory.mkdir(mode=0o700, exist_ok=True)
    artifact = directory / f"{NAME}.so"
    marker = directory / "verified.sha256"
    if not force and marker.is_file() and artifact.is_file() and marker.read_text().strip() == digest(artifact):
        LOG.info("复用验证过的插件构建（Hyprland %s）", build["version"])
        return artifact

    marker.unlink(missing_ok=True)
    headers = run("pkg-config", "--modversion", "hyprland")
    if headers != build["version"]:
        raise ValueError(f'Hyprland {build["version"]} 与开发头文件 {headers} 版本不一致')
    flags = shlex.split(run("pkg-config", "--cflags", "hyprland", "xcb", "glesv2"))
    libraries = shlex.split(run("pkg-config", "--libs", "xcb", "glesv2"))
    LOG.info("正在为 Hyprland %s 编译插件", build["version"])
    with tempfile.TemporaryDirectory(prefix=".build-", dir=directory) as temporary:
        temporary = Path(temporary)
        snapshot = temporary / SOURCE.name
        candidate = temporary / artifact.name
        snapshot.write_bytes(source)
        run("g++", "-std=c++23", "-O2", "-fPIC", "-shared", *flags, snapshot, "-o", candidate, *libraries, timeout=90)
        probe_snapshot = temporary / WPS_PROBE.name
        probe_snapshot.write_bytes(probe_source)
        probe = temporary / "wps-xwayland-probe"
        probe_flags = shlex.split(run("pkg-config", "--cflags", "--libs", "xcb", "wayland-client"))
        run("cc", "-std=c11", "-O2", probe_snapshot, "-o", probe, *probe_flags, timeout=45)
        qt_probes = []
        qt_snapshot = temporary / QT_PROBE.name
        qt_snapshot.write_bytes(qt_source)
        for major, _ in qt_versions:
            qt_probe = temporary / f"qt{major}-dialog"
            qt_flags = shlex.split(run("pkg-config", "--cflags", "--libs", f"Qt{major}Widgets"))
            run("g++", "-std=c++17", "-fPIC", "-O2", qt_snapshot, "-o", qt_probe, *qt_flags, timeout=45)
            qt_probes.append((qt_probe, "wpsoffice" if major == 5 else "wechat"))
        smoke_test(hyprland, socket, candidate, probe, qt_probes, rules, actions)
        os.replace(candidate, artifact)
        proof = temporary / marker.name
        proof.write_text(digest(artifact) + "\n")
        os.replace(proof, marker)
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="执行检查而不在当前会话加载")
    parser.add_argument("--force", action="store_true", help="重新编译和验证，无论是否存在缓存")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("请以运行 Hyprland 的普通用户执行")
    home = Path.home()
    cache = xdg("XDG_CACHE_HOME", home / ".cache") / NAME
    state = xdg("XDG_STATE_HOME", home / ".local/state") / NAME
    cache.mkdir(parents=True, mode=0o700, exist_ok=True)
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (cache / "check.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        logging.basicConfig(level=logging.INFO, format="%(message)s",
                            handlers=[logging.StreamHandler(), logging.FileHandler(state / "last-check.log", mode="w")])
        try:
            executable = shutil.which("Hyprland")
            if not executable:
                raise ValueError("找不到 Hyprland 可执行文件")
            hyprland = Path(executable).resolve()
            build, socket = session_build(hyprland)
            artifact = verified_artifact(hyprland, build, socket, cache, args.force)
            if args.check_only:
                return 0
            if session_build(hyprland) != (build, socket):
                raise ValueError("检查期间 Hyprland 已更新，需重新登录后检查")
            if plugin_loaded():
                LOG.info("当前会话已经加载插件")
                return 0
            loaded = False
            try:
                load_plugin(artifact)
                loaded = True
                if run("hyprctl", "reload", "config-only") != "ok" or run("hyprctl", "configerrors"):
                    raise ValueError("加载插件后的配置刷新失败")
            except (OSError, ValueError, subprocess.SubprocessError):
                if loaded:
                    with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
                        run("hyprctl", "plugin", "unload", artifact)
                artifact.with_name("verified.sha256").unlink(missing_ok=True)
                raise
            LOG.info("已在当前会话加载验证过的插件")
            return 0
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            LOG.error("本次未能完成插件检查或加载\n%s", error)
            return 1


if __name__ == "__main__":
    sys.exit(main())
