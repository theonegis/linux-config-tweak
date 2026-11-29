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


# The built-in Settings entry bypasses desktop-file icon overrides.
SETTINGS_ICON_EDITS = (
    (
        Path("Services/AppSearchService.qml"),
        'icon: "svg+corner:" + dmsLogoPath + "|settings",\n                cornerIcon: "settings",',
        'icon: "preferences-system",',
    ),
    (
        Path("Modules/Dock/DockAppButton.qml"),
        'id: coreIcon\n\n                anchors.centerIn: parent\n',
        'id: coreIcon\n\n                anchors.centerIn: parent\n'
        '                width: iconSize\n'
        '                height: iconSize\n',
    ),
)


TRASH_ICON_EDITS = (
    (
        Path("Modules/Dock/DockTrashButton.qml"),
        'width: actualIconSize - 4\n            height: actualIconSize - 4',
        'width: actualIconSize\n            height: actualIconSize',
    ),
    (
        Path("Modules/Dock/DockTrashButton.qml"),
        'TrashService.isEmpty ? "user-trash" : "user-trash-full"',
        'TrashService.isEmpty ? "colloid-dock-trash-empty" : "colloid-dock-trash-full"',
    ),
)


AUTO_DOCK_EDGE_EDITS = (
    (
        Path("Modules/Dock/DockAppButton.qml"),
        'import QtQuick.Effects\n',
        'import QtQuick.Effects\nimport TrayArtwork 1.0\n',
    ),
    (
        Path("Modules/Dock/DockAppButton.qml"),
        '            Image {\n                id: iconImg\n',
        """            ArtworkBounds {
                id: dockArtwork
            }

            Image {
                id: iconImg

                readonly property bool needsEdge: status === Image.Ready
                    && dockArtwork.needsDockEdgeForSource(source)
""",
    ),
    (
        Path("Modules/Dock/DockAppButton.qml"),
        '            Rectangle {\n                width: actualIconSize\n                height: actualIconSize\n                anchors.centerIn: parent\n                visible: !coreIcon.visible',
        """            Image {
                anchors.fill: iconImg
                visible: iconImg.visible && iconImg.needsEdge
                source: visible ? Paths.resolveIconPath("colloid-dock-white-edge") : ""
                sourceSize: iconImg.sourceSize
                opacity: iconImg.opacity
                smooth: true
                mipmap: true
            }

            Rectangle {
                width: actualIconSize
                height: actualIconSize
                anchors.centerIn: parent
                visible: !coreIcon.visible""",
    ),
)


APP_ARTWORK_EDITS = (
    (
        Path("Common/Paths.qml"),
        "import qs.Services\n",
        "import qs.Services\nimport TrayArtwork 1.0\n",
    ),
    (
        Path("Common/Paths.qml"),
        "    function getAppIcon(appId: string, desktopEntry: var): string {\n",
        """    ArtworkBounds { id: appArtwork }

    function colloidAppArtwork(source: string): string {
        const theme = IconThemeService.managedTheme;
        if (source.startsWith("file://") && /^Colloid(?:-|$)/i.test(theme)
                && typeof appArtwork.appIconArtwork === "function")
            return appArtwork.appIconArtwork(source);
        return source;
    }

    function getAppIcon(appId: string, desktopEntry: var): string {
""",
    ),
    (
        Path("Common/Paths.qml"),
        "            return themedIconPath(desktopEntry.icon);",
        """            const icon = String(desktopEntry.icon);
            if (icon.startsWith("/") || icon.startsWith("~/") || icon.startsWith("file://"))
                return resolveIconUrl(icon);
            return themedIconPath(icon);""",
    ),
    (
        Path("Modules/Dock/DockAppButton.qml"),
        "                    return Paths.getAppIcon(appData.appId, cachedDesktopEntry);",
        """                    const source = Paths.getAppIcon(appData.appId, cachedDesktopEntry);
                    return Paths.isDmsAppId(appData.appId) ? source : Paths.colloidAppArtwork(source);""",
    ),
    (
        Path("DCommon/Widgets/AppIconRenderer.qml"),
        "    required property int iconSize\n",
        "    required property int iconSize\n    property string resolvedAppArtwork: \"\"\n",
    ),
    (
        Path("DCommon/Widgets/AppIconRenderer.qml"),
        "        return Paths.resolveIconPath(iconValue);",
        "        return resolvedAppArtwork || Paths.resolveIconPath(iconValue);",
    ),
    *(
        (
            Path(f"Modals/DLauncherV2/Components/{view}.qml"),
            "iconValue: root.iconValue\n",
            "iconValue: root.iconValue\n" + " " * indent
            + 'resolvedAppArtwork: root.item?.type === "app" && root.item?.iconType === "image"'
            + ' ? Paths.colloidAppArtwork(Paths.resolveIconUrl(root.iconValue)) : ""\n',
        )
        for view, indent in (("LauncherRow", 8), ("LauncherTile", 20))
    ),
)


def apply_icon_edits(ui, label, replacements):
    edits = {}
    for relative_path, before, after in replacements:
        path = ui / relative_path
        if not path.is_file():
            print(f"Dux {label} icon override skipped: {relative_path} is missing", file=sys.stderr)
            return
        contents = edits[path] if path in edits else path.read_text(encoding="utf-8")
        if contents.count(before) != 1:
            print(f"Dux {label} icon override skipped: {relative_path} changed upstream", file=sys.stderr)
            return
        edits[path] = contents.replace(before, after, 1)

    for path, contents in edits.items():
        path.chmod(0o644)
        path.write_text(contents, encoding="utf-8")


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
                apply_icon_edits(ui, "Settings", SETTINGS_ICON_EDITS)
                apply_icon_edits(ui, "Trash", TRASH_ICON_EDITS)
                apply_icon_edits(ui, "automatic white edge", AUTO_DOCK_EDGE_EDITS)
                apply_icon_edits(ui, "Colloid app artwork", APP_ARTWORK_EDITS)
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
