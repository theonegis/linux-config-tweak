#!/usr/bin/env python3
"""Prepare a tray override from the UI bundled with the installed Dux binary."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "TrayItemIcon.upstream.qml"
NORMALIZED = ROOT / "TrayItemIcon.normalized.qml"
WIDGET = Path("Modules/DBar/Widgets/TrayItemIcon.qml")
LIBRARY = ROOT / "modules" / "TrayArtwork" / "libtrayartwork.so"


def cache_key(binary):
    digest = hashlib.sha256()
    for path in (binary, UPSTREAM, NORMALIZED, LIBRARY, Path(__file__)):
        with path.open("rb") as file:
            digest.update(hashlib.file_digest(file, "sha256").digest())
    return digest.hexdigest()[:24]


def bundled_ui(binary, scratch):
    # Let Dux materialize its own resources in a private runtime with no session.
    runtime = scratch / "runtime"
    runtime.mkdir(mode=0o700)
    env = os.environ.copy()
    for key in ("DMS_SHELL_DIR", "DMS_SOCKET", "DMS_LOG_FILE", "HYPRLAND_INSTANCE_SIGNATURE",
                "WAYLAND_DISPLAY", "DISPLAY", "SWAYSOCK", "NIRI_SOCKET", "NOTIFY_SOCKET"):
        env.pop(key, None)
    env.update(XDG_RUNTIME_DIR=str(runtime), DBUS_SESSION_BUS_ADDRESS="unix:path=/dev/null")
    for key in ("CONFIG", "CACHE", "DATA", "STATE"):
        env[f"XDG_{key}_HOME"] = str(scratch / key.lower())
    report = subprocess.run([binary, "doctor", "--json"], env=env,
                            capture_output=True, timeout=12, check=False)
    data = json.loads(report.stdout)
    for result in data.get("results", []):
        if result.get("name") == "DMS Shell":
            path = Path(result.get("details") or "").resolve()
            if path.is_relative_to(runtime) and (path / "shell.qml").is_file():
                return path
    raise RuntimeError("Dux did not expose its bundled UI in the isolated runtime")


def apply_tray_rule(ui):
    widget = ui / WIDGET
    if not widget.is_file():
        raise RuntimeError("the bundled UI no longer contains the expected tray component")

    # Keep upstream edits when they do not overlap the tray customization.
    merged = subprocess.run(["/usr/bin/git", "merge-file", "-p", widget, UPSTREAM, NORMALIZED],
                            capture_output=True, timeout=5, check=False)
    if merged.returncode:
        raise RuntimeError("upstream tray changes overlap the local normalization")
    if merged.stdout.count(b"import TrayArtwork 1.0") != 1:
        raise RuntimeError("the merged tray component is missing its normalization import")

    widget.parent.chmod(0o755)
    widget.chmod(0o644)
    widget.write_bytes(merged.stdout)


def prepare(binary, cache):
    key = cache_key(binary)
    failed = cache / "failed"
    destination = cache / key
    with (cache / "prepare.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if failed.is_file() and failed.read_text().strip() == key:
            raise RuntimeError("this Dux build previously failed to start with the tray override")
        if (destination / "shell.qml").is_file() and (destination / WIDGET).is_file():
            return destination

        with tempfile.TemporaryDirectory(prefix="extract-", dir=cache) as temporary:
            scratch = Path(temporary)
            try:
                ui = bundled_ui(binary, scratch)
                apply_tray_rule(ui)
                ui.chmod(ui.stat().st_mode | stat.S_IWUSR)
                ui.rename(destination)
            finally:
                # Dux extracts read-only directories. Here we only clean up the private probe.
                for folder, _, _ in os.walk(scratch):
                    Path(folder).chmod(0o700)
    return destination


if __name__ == "__main__":
    try:
        runtime = Path(os.environ["XDG_RUNTIME_DIR"])
        cache = runtime / "dms-tray-uniform"
        cache.mkdir(mode=0o700, exist_ok=True)
        print(prepare(Path(sys.argv[1]), cache))
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Dux tray customization skipped: {error}", file=sys.stderr)
        sys.exit(1)
