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
                "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "DISPLAY", "SWAYSOCK", "NIRI_SOCKET", "NOTIFY_SOCKET"):
        env.pop(key, None)
    env.update(XDG_RUNTIME_DIR=str(runtime), DBUS_SESSION_BUS_ADDRESS="unix:path=/dev/null",
               QT_QPA_PLATFORM="offscreen")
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


INPUT_METHOD_EDITS = (
    (
        Path("Common/BarWidgetCatalog.qml"),
        '        {\n            "id": "systemTray",',
        """        {
            "id": "inputMethod",
            "text": I18n.tr("Input method"),
            "description": I18n.tr("Fcitx input method and WowType mode"),
            "icon": "keyboard",
            "section": "right"
        },
        {
            "id": "systemTray",""",
    ),
    (
        Path("Modules/DBar/WidgetModel.js"),
        '    "systemTray": "systemTrayComponent",',
        '    "inputMethod": "systemTrayComponent",\n    "systemTray": "systemTrayComponent",',
    ),
    (
        Path("Modules/SurfaceWidgets/SurfaceWidgetFactory.qml"),
        "import Quickshell.Services.SystemTray\n",
        "",
    ),
    (
        Path("Modules/SurfaceWidgets/SurfaceWidgetFactory.qml"),
        """            visible: SettingsData.getFilteredScreens("systemTray").includes(surfaceContext.screen) && SystemTray.items.values.length > 0""",
        """            inputMethodOnly: widgetData?.widgetId === "inputMethod"
            inputMethodSeparate: SettingsData.getFilteredScreens("inputMethod").includes(surfaceContext.screen)
                && [barConfig?.leftWidgets, barConfig?.centerWidgets, barConfig?.rightWidgets].some(
                    widgets => WidgetModel.normalize(widgets).some(widget => widget.widgetId === "inputMethod" && widget.enabled)
                )
            showOnScreen: SettingsData.getFilteredScreens(inputMethodOnly ? "inputMethod" : "systemTray").includes(surfaceContext.screen)""",
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        """    readonly property var allTrayItems: TrayMenuManager.filterEnvHidden(SystemTray.items.values)
    function getTrayItemKey(item) {
        return TrayMenuManager.getTrayItemKey(item, root.allTrayItems);
    }""",
        """    property bool inputMethodOnly: false
    property bool inputMethodSeparate: false
    property bool showOnScreen: true
    readonly property var availableTrayItems: TrayMenuManager.filterEnvHidden(SystemTray.items.values)
    readonly property var allTrayItems: availableTrayItems.filter(acceptsTrayItem)

    function acceptsTrayItem(item) {
        const isFcitx = item?.id === "Fcitx";
        return inputMethodOnly ? isFcitx : !inputMethodSeparate || !isFcitx;
    }

    function getTrayItemKey(item) {
        return TrayMenuManager.getTrayItemKey(item, root.availableTrayItems);
    }""",
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        '            const request = TrayMenuManager.claimMenuRequest(root.parentScreen?.name);',
        '            const request = TrayMenuManager.claimMenuRequest(root.parentScreen?.name, root.acceptsTrayItem);',
    ),
    (
        Path("Common/TrayMenuManager.qml"),
        """    function claimMenuRequest(instanceScreenName) {
        if (!_pendingMenuRequest)
            return null;
        if (_pendingMenuRequest.screenName && _pendingMenuRequest.screenName !== instanceScreenName)
            return null;""",
        """    function claimMenuRequest(instanceScreenName, acceptsItem) {
        if (!_pendingMenuRequest)
            return null;
        if (_pendingMenuRequest.screenName && _pendingMenuRequest.screenName !== instanceScreenName)
            return null;
        if (acceptsItem && !acceptsItem(findTrayItem(_pendingMenuRequest.itemId)))
            return null;""",
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        '        return SessionData.isHiddenTrayId(key);',
        '        return !root.inputMethodOnly && SessionData.isHiddenTrayId(key);',
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        '    readonly property var allSortedTrayItemKeys: allSortedTrayItems.map(item => getTrayItemKey(item))',
        '    readonly property var allSortedTrayItemKeys: sortByPreferredOrder(availableTrayItems, _trayOrderTrigger).map(item => getTrayItemKey(item))',
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        """        const targetIndex = Math.max(0, Math.min(root.automaticVisibleItemLimit - 1, fullOrder.length));
        fullOrder.splice(targetIndex, 0, movedKey);""",
        """        const trayOrder = allSortedTrayItems.map(item => getTrayItemKey(item)).filter(key => key !== movedKey);
        const targetKey = trayOrder[Math.max(0, root.automaticVisibleItemLimit - 1)];
        fullOrder.splice(targetKey ? fullOrder.indexOf(targetKey) : fullOrder.length, 0, movedKey);""",
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        '    visible: allTrayItems.length > 0',
        '    visible: showOnScreen && allTrayItems.length > 0',
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        """    readonly property real trayIconSize: Theme.barIconSize(root.barThickness, undefined, root.barConfig?.maximizeWidgetIcons, root.barConfig?.iconScale)
    readonly property real trayItemSize: trayIconSize + Theme.spacingXS + Theme.spacingXXS""",
        """    readonly property real trayIconSize: Theme.barIconSize(root.barThickness, inputMethodOnly ? -4 : undefined, root.barConfig?.maximizeWidgetIcons, root.barConfig?.iconScale)
    readonly property real trayItemSize: inputMethodOnly ? trayIconSize : trayIconSize + Theme.spacingXS + Theme.spacingXXS""",
    ),
    (
        Path("Modules/DBar/Widgets/SystemTrayBar.qml"),
        """                    if (mouse.button === Qt.LeftButton) {
                        dragHandler.dragStartPos = Qt.point(mouse.x, mouse.y);""",
        """                    if (mouse.button === Qt.LeftButton && !root.inputMethodOnly) {
                        dragHandler.dragStartPos = Qt.point(mouse.x, mouse.y);""",
    ),
    (
        Path("Modules/DBar/Widgets/TrayMenuContent.qml"),
        """            DIcon {
                anchors.right: parent.right""",
        """            DIcon {
                visible: visibilityToggleArea.enabled
                anchors.right: parent.right""",
    ),
    (
        Path("Modules/DBar/Widgets/TrayMenuContent.qml"),
        "                id: visibilityToggleArea\n",
        "                id: visibilityToggleArea\n                enabled: !root.bar?.inputMethodOnly\n",
    ),
)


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


DOCK_BUTTON = Path("Modules/Dock/DockAppButton.qml")
DOCK_ICON_GEOMETRY_EDITS = (
    (
        DOCK_BUTTON,
        "import QtQuick\n",
        "import QtQuick\nimport TrayArtwork 1.0 as Genie\n",
    ),
    (
        DOCK_BUTTON,
        "    function isToplevelFocused(toplevel) {\n",
        """    Genie.DockIconGeometry {
        active: {
            const context = root.dockApps?.surfaceContext;
            return CompositorService.isHyprland && context?.kind === "dock" && context.live;
        }
        edge: root.dockApps?.surfaceContext?.axis?.edge ?? ""
        icon: coreIcon.visible ? coreIcon : iconImg.visible ? iconImg : iconFallback.visible ? iconFallback : steamIconFallback
        addresses: {
            if (!active)
                return [];
            const windows = root.appData?.type === "grouped" ? root.getGroupedToplevels() : [root.getToplevelObject()];
            return windows.map(window => CompositorService.hyprlandAddressFor(window));
        }
    }

    function isToplevelFocused(toplevel) {
""",
    ),
    (
        DOCK_BUTTON,
        "            Rectangle {\n                width: actualIconSize\n                height: actualIconSize\n                anchors.centerIn: parent\n                visible: !coreIcon.visible",
        "            Rectangle {\n                id: iconFallback\n                width: actualIconSize\n                height: actualIconSize\n                anchors.centerIn: parent\n                visible: !coreIcon.visible",
    ),
    (
        DOCK_BUTTON,
        '            DIcon {\n                anchors.centerIn: parent\n                size: actualIconSize\n                name: "sports_esports"',
        '            DIcon {\n                id: steamIconFallback\n                anchors.centerIn: parent\n                size: actualIconSize\n                name: "sports_esports"',
    ),
)


DOCK_INDICATOR_MODEL = """        %s {
            spacing: Theme.spacingXXS
            width: implicitWidth
            height: implicitHeight

            Repeater {
                model: {
"""


DOCK_ICON_OPACITY_EDITS = tuple(
    (
        DOCK_BUTTON,
        f"{visibility}\n                opacity: root.isMinimized ? 0.4 : 1\n",
        f"{visibility}\n",
    )
    for visibility in (
        "                visible: status === Image.Ready && !coreIcon.visible",
        "                visible: !coreIcon.visible && iconImg.status !== Image.Ready && appData && appData.appId && !Paths.isSteamApp(appData.appId)",
        "                visible: !coreIcon.visible && iconImg.status !== Image.Ready && appData && appData.appId && Paths.isSteamApp(appData.appId)",
    )
)


MINIMIZED_WINDOW_EDITS = (
    (
        Path("Services/CompositorService.qml"),
        "    function specialWorkspaceName(toplevel) {\n",
        """    function isManagedMinimizedWindow(toplevel) {
        const address = hyprlandAddressFor(toplevel).replace(/^0x/i, "");
        return !!address && specialWorkspaceName(toplevel) === "minimized-0x" + address;
    }

    function specialWorkspaceName(toplevel) {
""",
    ),
    (
        Path("Services/HyprlandService.qml"),
        "    function focusWindow(windowAddress) {\n",
        """    function restoreManagedWindow(address) {
        if (!luaConfigActive || !/^(?:0x)?[0-9a-f]+$/i.test(address))
            return false;
        const selector = luaString(windowSelector(address));
        Hyprland.dispatch(`function() require("window-actions").activate(${selector}) end`);
        return true;
    }

    function restoreChatGPTFromTray(item) {
        if (luaConfigActive && item?.tooltipTitle === "ChatGPT" && /^chrome_status_icon_[0-9]+$/.test(item.id))
            Hyprland.dispatch('function() require("window-actions").activate_minimized_app("chatgpt") end');
    }

    function focusWindow(windowAddress) {
""",
    ),
    (
        Path("Modules/SurfaceWidgets/ApplicationStrip.qml"),
        "    readonly property var visibleWindows: options.currentWorkspace && dockScreen ? CompositorService.filterCurrentWorkspace(CompositorService.sortedToplevels, dockScreen.name) : CompositorService.sortedToplevels\n",
        """    readonly property var visibleWindows: {
        const all = CompositorService.sortedToplevels;
        if (!options.currentWorkspace || !dockScreen)
            return all;
        const current = CompositorService.filterCurrentWorkspace(all, dockScreen.name);
        if (!options.restoreSpecialWorkspaceOnClick || !HyprlandService.luaConfigActive)
            return current;
        return all.filter(window => current.includes(window) || CompositorService.isManagedMinimizedWindow(window));
    }
""",
    ),
    (
        DOCK_BUTTON,
        """    readonly property bool isMinimized: {
        if (!CompositorService.supportsMinimize || !appData) {
            return false;
        }

        switch (appData.type) {
        case "window":
            return getToplevelObject()?.minimized === true;
        case "grouped":
            {
                const toplevels = getGroupedToplevels();
                return toplevels.length > 0 && toplevels.every(t => t.minimized);
            }
        default:
            return false;
        }
    }
""",
        """    function isToplevelMinimized(toplevel) {
        return (CompositorService.supportsMinimize && toplevel?.minimized === true)
            || (root.options.restoreSpecialWorkspaceOnClick && CompositorService.isManagedMinimizedWindow(toplevel));
    }

    readonly property bool isMinimized: {
        if (appData?.type === "window")
            return isToplevelMinimized(getToplevelObject());
        if (appData?.type === "grouped") {
            const toplevels = getGroupedToplevels();
            return toplevels.length > 0 && toplevels.every(t => isToplevelMinimized(t));
        }
        return false;
    }
""",
    ),
    (
        DOCK_BUTTON,
        "        HyprlandService.toggleSpecial(specialName);\n",
        """        if (CompositorService.isManagedMinimizedWindow(waylandToplevel)
            && HyprlandService.restoreManagedWindow(CompositorService.hyprlandAddressFor(waylandToplevel)))
            return true;

        HyprlandService.toggleSpecial(specialName);
""",
    ),
    (
        DOCK_BUTTON,
        "        const nextToplevel = toplevels[(currentIndex + 1) % toplevels.length];\n",
        """        const minimized = root.options.restoreSpecialWorkspaceOnClick
            ? toplevels.find(t => CompositorService.isManagedMinimizedWindow(t)) : null;
        const nextToplevel = minimized ?? toplevels[(currentIndex + 1) % toplevels.length];
""",
    ),
) + tuple(
    (
        DOCK_BUTTON,
        DOCK_INDICATOR_MODEL % layout,
        (DOCK_INDICATOR_MODEL % layout)
        + """                    if (root.isMinimized && root.options.indicatorStyle === "circle")
                        return 1;
""",
    )
    for layout in ("Row", "Column")
)


TRAY_WINDOW_ACTIVATION_EDITS = tuple(
    (Path("Modules/DBar/Widgets") / file, "import qs.Common\n", "import qs.Common\nimport qs.Services\n")
    for file in ("TrayOverflowGrid.qml", "TrayOverflowMenu.qml")
) + tuple(
    (
        Path("Modules/DBar/Widgets") / file,
        f"{indent}{item}.activate();\n",
        f"{indent}HyprlandService.restoreChatGPTFromTray({item});\n{indent}{item}.activate();\n",
    )
    for file, item, indent in (
        ("SystemTrayBar.qml", "trayItem", " " * 12),
        ("SystemTrayBar.qml", "delegateRoot.trayItem", " " * 24),
        ("TrayOverflowGrid.qml", "overflowItemRoot.trayItem", " " * 24),
        ("TrayOverflowMenu.qml", "item", " " * 20),
    )
)


WALLPAPER_BACKGROUND = Path("Modules/WallpaperBackground.qml")
STARTUP_WALLPAPER_EDITS = (
    (
        WALLPAPER_BACKGROUND,
        "        updatesEnabled: root.renderActive || root._settleFrames > 0\n",
        "        updatesEnabled: root.renderActive || root._settleFrames > 0 || root.savingStartupWallpaper\n",
    ),
    (
        WALLPAPER_BACKGROUND,
        "            readonly property bool idleShellLocked: IdleService.isShellLocked\n",
        """            readonly property bool startupWallpaperReady: CompositorService.isHyprland && wallpaperWindow.visible
                && !effectActive && !backdropBusy && !framePending && width > 0 && height > 0
            readonly property string startupWallpaperKey: JSON.stringify([
                modelData.name, wallpaperSource, currentSource, settingsWallpaperFillMode, settingsWallpaperBackgroundColor,
                backdropLoader.item?.renderKey ?? "", width, height
            ])
            property bool savingStartupWallpaper: false

            onStartupWallpaperKeyChanged: saveStartupWallpaper.restart()
            onStartupWallpaperReadyChanged: if (startupWallpaperReady)
                saveStartupWallpaper.restart()

            Timer {
                id: saveStartupWallpaper
                interval: 3000
                onTriggered: {
                    if (!root.startupWallpaperReady || root.savingStartupWallpaper)
                        return;
                    const cache = Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache";
                    const file = cache + "/dms-tray-uniform/startup-" + encodeURIComponent(modelData.name);
                    const pending = file + ".pending.png";
                    const key = root.startupWallpaperKey;
                    const scale = Math.min(1, 1920 / Math.max(root.width, root.height));
                    const size = Qt.size(Math.ceil(root.width * scale), Math.ceil(root.height * scale));

                    root.savingStartupWallpaper = true;
                    if (!root.grabToImage(result => {
                        root.savingStartupWallpaper = false;
                        if (root.startupWallpaperReady && root.startupWallpaperKey === key && result.saveToFile(pending))
                            Quickshell.execDetached(["/usr/bin/mv", "-f", "--", pending, file + ".png"]);
                    }, size))
                        root.savingStartupWallpaper = false;
                }
            }

            readonly property bool idleShellLocked: IdleService.isShellLocked
""",
    ),
)


def apply_optional_edits(ui, label, replacements):
    edits = {}
    for relative_path, before, after in replacements:
        path = ui / relative_path
        if not path.is_file():
            print(f"Dux {label} override skipped: {relative_path} is missing", file=sys.stderr)
            return False
        contents = edits[path] if path in edits else path.read_text(encoding="utf-8")
        if contents.count(before) != 1:
            print(f"Dux {label} override skipped: {relative_path} changed upstream", file=sys.stderr)
            return False
        edits[path] = contents.replace(before, after, 1)

    for path, contents in edits.items():
        path.chmod(0o644)
        path.write_text(contents, encoding="utf-8")
    return True


def prepare(binary, cache, runtime_cache):
    key = cache_key(binary)
    failed = runtime_cache / "failed"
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
                apply_optional_edits(ui, "input method capsule", INPUT_METHOD_EDITS)
                apply_optional_edits(ui, "Settings icon", SETTINGS_ICON_EDITS)
                apply_optional_edits(ui, "Trash icon", TRASH_ICON_EDITS)
                apply_optional_edits(ui, "automatic white edge icon", AUTO_DOCK_EDGE_EDITS)
                apply_optional_edits(ui, "Colloid app artwork icon", APP_ARTWORK_EDITS)
                apply_optional_edits(ui, "Dock icon geometry", DOCK_ICON_GEOMETRY_EDITS)
                apply_optional_edits(ui, "Dock icon opacity", DOCK_ICON_OPACITY_EDITS)
                apply_optional_edits(ui, "startup wallpaper", STARTUP_WALLPAPER_EDITS)
                if apply_optional_edits(ui, "minimized Dock windows", MINIMIZED_WINDOW_EDITS):
                    apply_optional_edits(ui, "ChatGPT tray restoration", TRAY_WINDOW_ACTIVATION_EDITS)
                ui.chmod(ui.stat().st_mode | stat.S_IWUSR)
                if destination.exists() or destination.is_symlink():
                    # Move an incomplete entry aside so the generated directory can be published atomically.
                    destination.rename(scratch / "previous")
                ui.rename(destination)
            finally:
                # Dux extracts read-only directories. Here we only clean up the private probe.
                for folder, _, _ in os.walk(scratch):
                    Path(folder).chmod(0o700)
    return destination


if __name__ == "__main__":
    try:
        runtime_cache = Path(os.environ["XDG_RUNTIME_DIR"]) / "dms-tray-uniform"
        cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        cache = cache_home / "dms-tray-uniform"
        runtime_cache.mkdir(mode=0o700, exist_ok=True)
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        print(prepare(Path(sys.argv[1]), cache, runtime_cache))
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Dux tray customization skipped: {error}", file=sys.stderr)
        sys.exit(1)
