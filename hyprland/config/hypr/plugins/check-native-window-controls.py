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
LOG = logging.getLogger(NAME)

NESTED_CONFIG = """
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
hl.config({
    animations = { enabled = false },
    xwayland = { enabled = false },
    general = { border_size = 2 },
    decoration = { rounding = 12 },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
})
hl.window_rule({ match = { class = ".*" }, float = true })
hl.window_rule({ match = { tag = "app-popup" }, rounding = 0, border_size = 0, decorate = false })
"""

# GTK reports the Wayland tiled-edge state it actually received in configure.
FIXTURE = """
from pathlib import Path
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


def xdg(name, fallback):
    value = Path(os.environ.get(name) or fallback)
    return value if value.is_absolute() else fallback


def run(*command, env=None, timeout=5):
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise ValueError(f"{Path(command[0]).name} 执行失败（{result.returncode}）\n{details}")
    return result.stdout.strip()


def query(command, env=None):
    return json.loads(run("hyprctl", "-j", command, env=env))


def session_build(hyprland):
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not signature or not runtime:
        raise ValueError("请在当前 Hyprland 会话内运行")
    instance = next((item for item in query("instances") if item["instance"] == signature), None)
    if not instance or not instance.get("wl_socket"):
        raise ValueError("找不到当前会话的 Wayland 套接字")
    running = query("version")
    installed = json.loads(run(hyprland, "--version-json"))
    build = installed.get("abiHash")
    active_exe = Path("/proc") / str(instance["pid"]) / "exe"
    if (not build or running.get("abiHash") != build or running.get("version") != installed.get("version")
            or not hyprland.samefile(active_exe)):
        raise ValueError("磁盘上的 Hyprland 与当前会话不同，需重新登录后检查")
    socket = Path(runtime) / instance["wl_socket"]
    if not socket.is_socket():
        raise ValueError(f"无法连接当前 Wayland 套接字 {socket}")
    return installed, socket


@contextlib.contextmanager
def subprocess_group(command, env, output):
    process = subprocess.Popen(command, env=env, stdout=output, stderr=subprocess.STDOUT,
                               start_new_session=True)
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


def smoke_test(hyprland, socket, artifact):
    # Keep the private Unix socket path within Linux's sockaddr_un limit.
    with tempfile.TemporaryDirectory(prefix="nwc-", dir="/tmp") as temporary:
        root = Path(temporary)
        config = root / "hyprland.lua"
        config.write_text(NESTED_CONFIG)
        env = os.environ.copy()
        for key in ("HYPRLAND_INSTANCE_SIGNATURE", "DISPLAY", "WAYLAND_SOCKET", "GTK_THEME",
                    "DBUS_SESSION_BUS_ADDRESS", "GDK_SCALE"):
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
                    if not monitors or any(not monitor["name"].startswith("WAYLAND-") for monitor in monitors):
                        raise ValueError("嵌套 Hyprland 没有进入 Wayland 后端")
                    if run("hyprctl", "configerrors", env=env):
                        raise ValueError("嵌套 Hyprland 配置有误")
                    load_plugin(artifact, env)
                    with subprocess_group([sys.executable, "-c", FIXTURE, marker], env, output) as fixture:
                        def valid_dialog():
                            clients = {client["title"]: client for client in query("clients", env)
                                       if client.get("pid") == fixture.pid and client.get("mapped")}
                            main = clients.get("nwc-check-main")
                            dialog = clients.get("nwc-check-dialog")
                            if not (main and dialog and marker.exists()):
                                return False
                            if not main["floating"] or "app-popup" in main["tags"] or "app-popup" not in dialog["tags"]:
                                return False
                            if not dialog["floating"] or dialog["xwayland"] or dialog["fullscreen"] != 0:
                                return False
                            for client, expected in ((main, "12"), (dialog, "0")):
                                if run("hyprctl", "getprop", f'address:{client["address"]}', "rounding", env=env) != expected:
                                    return False
                            return True

                        wait_for(valid_dialog, fixture, "GTK 普通窗口与浮动弹窗")
                        if nested.poll() is not None:
                            raise ValueError("嵌套 Hyprland 在测试期间退出")
            except (OSError, ValueError, subprocess.SubprocessError):
                LOG.error("嵌套会话日志（末尾）\n%s", "\n".join(log.read_text(errors="replace").splitlines()[-14:]))
                raise
    LOG.info("GTK 普通窗口与浮动弹窗验证通过")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_artifact(hyprland, build, socket, cache, force):
    source = SOURCE.read_bytes()
    key = hashlib.sha256()
    for payload in (json.dumps(build, sort_keys=True).encode(), digest(hyprland).encode(),
                    SCRIPT.read_bytes(), source):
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
    flags = shlex.split(run("pkg-config", "--cflags", "hyprland"))
    LOG.info("正在为 Hyprland %s 编译插件", build["version"])
    with tempfile.TemporaryDirectory(prefix=".build-", dir=directory) as temporary:
        temporary = Path(temporary)
        snapshot = temporary / SOURCE.name
        candidate = temporary / artifact.name
        snapshot.write_bytes(source)
        run("g++", "-std=c++23", "-O2", "-fPIC", "-shared", *flags, snapshot, "-o", candidate, timeout=90)
        smoke_test(hyprland, socket, candidate)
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
