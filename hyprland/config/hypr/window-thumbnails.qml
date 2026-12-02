pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Widgets

ShellRoot {
    id: root

    property string mode: "overview"
    property string startingAddress: ""
    property int steps: 0
    property list<HyprlandToplevel> cycleWindows: []

    readonly property bool cycling: mode !== "overview"
    readonly property int startingIndex: Math.max(0, cycleWindows.findIndex(window => window?.address === startingAddress))
    readonly property int selection: cycling ? selectedIndex() : -1

    function showPicker(animate: bool): void {
        if (!animate) {
            pickerIntro.stop();
            panel.scale = 1;
            panel.opacity = 1;
            panelLift.y = 0;
            backdrop.opacity = 1;
        }
        if (!overlay.visible) {
            overlay.visible = true;
            if (animate)
                pickerIntro.restart();
        }
        if (mode === "stack")
            canvas.forceActiveFocus();
        else
            grid.forceActiveFocus();
    }

    function hidePicker(): void {
        overlay.visible = false;
        mode = "overview";
        cycleWindows = [];
        pickerIntro.stop();
    }

    function selectedIndex(): int {
        const count = cycleWindows.length;
        if (!count)
            return -1;
        return ((startingIndex + steps) % count + count) % count;
    }

    function updateSelection(): void {
        if (mode !== "icons")
            return;
        const index = selection;
        grid.currentIndex = index;
        if (index >= 0 && index < grid.count)
            grid.positionViewAtIndex(index, GridView.Contain);
    }

    function step(direction: int, requestedMode: string): void {
        if (mode !== requestedMode) {
            const candidates = windowsForMode(requestedMode);
            if (!candidates.length)
                return;
            // Keep order and delegates stable when the overlay receives focus.
            cycleWindows = candidates.slice();
            startingAddress = Hyprland.activeToplevel?.address ?? "";
            steps = direction;
            mode = requestedMode;
        } else
            steps += direction;
        showPicker(false);
        updateSelection();
    }

    function confirmSelection(requestedMode: string): void {
        if (mode !== requestedMode)
            return;
        const window = cycleWindows[selection] ?? null;
        if (window)
            focusWindow(window);
        else
            hidePicker();
    }

    function isMinimized(window: HyprlandToplevel): bool {
        const info = window.lastIpcObject;
        const workspace = info?.workspace?.name ?? window.workspace?.name ?? "";
        return info?.minimized === true || window.wayland?.minimized === true
            || workspace.startsWith("special:minimized-");
    }

    function windowsForMode(requestedMode: string): list<HyprlandToplevel> {
        return requestedMode === "stack" ? stackWindows : mappedWindows;
    }

    function focusWindow(window: HyprlandToplevel): void {
        if (!window || !pickerWindows.includes(window))
            return;

        const address = (window.address.startsWith("0x") ? "" : "0x") + window.address;
        if (!/^0x[\da-f]+$/i.test(address))
            return;

        hidePicker();
        Quickshell.execDetached(["hyprctl", "eval", `require("window-actions").activate("address:${address}")`]);
    }

    readonly property list<HyprlandToplevel> mappedWindows: Hyprland.toplevels.values.filter(window => window.lastIpcObject?.mapped === true).sort((a, b) => {
        const first = a.lastIpcObject.focusHistoryID ?? -1;
        const second = b.lastIpcObject.focusHistoryID ?? -1;
        return (first < 0 ? Number.MAX_SAFE_INTEGER : first) - (second < 0 ? Number.MAX_SAFE_INTEGER : second);
    })
    readonly property list<HyprlandToplevel> stackWindows: mappedWindows.filter(window => !root.isMinimized(window))
    readonly property list<HyprlandToplevel> cycleCandidates: windowsForMode(mode)
    readonly property list<HyprlandToplevel> pickerWindows: cycling ? cycleWindows : mappedWindows
    onCycleCandidatesChanged: {
        if (!cycling)
            return;
        const index = selection;
        const selected = cycleWindows[index];
        const available = cycleWindows.filter(window => window && cycleCandidates.includes(window));
        if (available.length === cycleWindows.length)
            return;
        if (!available.length) {
            hidePicker();
            return;
        }
        cycleWindows = available;
        const survivor = available.indexOf(selected);
        steps = (survivor >= 0 ? survivor : index % available.length) - startingIndex;
        Qt.callLater(root.updateSelection);
    }
    onMappedWindowsChanged: {
        if (!cycling && overlay?.visible && !mappedWindows.length)
            hidePicker();
    }

    function refreshWindows(): void { Hyprland.refreshToplevels(); }

    Component.onCompleted: refreshWindows()

    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (["activewindowv2", "closewindow", "openwindow", "movewindowv2"].includes(event.name))
                Qt.callLater(root.refreshWindows);
            if (event.name !== "custom")
                return;
            switch (event.data) {
            case "window-stack:next": root.step(1, "stack"); break;
            case "window-stack:previous": root.step(-1, "stack"); break;
            case "window-stack:confirm": root.confirmSelection("stack"); break;
            case "window-icons:next": root.step(1, "icons"); break;
            case "window-icons:previous": root.step(-1, "icons"); break;
            case "window-icons:confirm": root.confirmSelection("icons"); break;
            }
        }
    }

    IpcHandler {
        target: "windows"
        function prepare(): void { root.refreshWindows(); }
        function open(): void {
            if (!root.mappedWindows.length)
                return;
            root.mode = "overview";
            root.showPicker(true);
        }
        function next(): void { root.step(1, "icons"); }
        function previous(): void { root.step(-1, "icons"); }
        function confirm(): void { root.confirmSelection("icons"); }
        function close(): void { root.hidePicker(); }
    }

    PanelWindow {
        id: overlay
        screen: Quickshell.screens.find(display => display.name === Hyprland.focusedMonitor?.name) ?? Quickshell.screens[0] ?? null
        visible: false
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "window-thumbnails"
        WlrLayershell.exclusionMode: ExclusionMode.Ignore
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

        FocusScope {
            id: canvas
            anchors.fill: parent
            focus: true
            Keys.onEscapePressed: root.hidePicker()

            Rectangle {
                id: backdrop
                anchors.fill: parent
                color: root.mode === "stack" ? "#bd091515" : "#32193027"

                MouseArea {
                    id: dismiss
                    anchors.fill: parent
                    onClicked: mouse => {
                        const position = panel.mapFromItem(dismiss, mouse.x, mouse.y);
                        if (root.mode === "stack" || !panel.contains(position))
                            root.hidePicker();
                    }
                }
            }

            Loader {
                anchors.fill: parent
                active: overlay.visible && root.mode === "stack"
                sourceComponent: WindowStack {
                    windows: root.cycleWindows
                    selectedIndex: root.selection
                    cyclePosition: root.startingIndex + root.steps
                }
            }

            Rectangle {
                id: panel
                visible: root.mode !== "stack"
                readonly property real iconScale: root.mode === "icons" ? 1.2 : 1
                readonly property int iconCellWidth: scaled(94)
                readonly property int contentMargin: root.cycling ? scaled(8) : 20
                readonly property int columns: Math.max(1, Math.min(
                    root.cycling ? 12 : 4,
                    root.cycling
                        ? Math.floor((canvas.width - 56 - 2 * contentMargin) / iconCellWidth)
                        : Math.floor((canvas.width - 76) / 258),
                    grid.count))
                readonly property int rows: Math.ceil(grid.count / columns)

                function scaled(value: int): int {
                    return Math.round(value * iconScale);
                }

                anchors.centerIn: parent
                width: Math.max(1, Math.min(canvas.width - 56, 2 * contentMargin + columns * (root.cycling ? iconCellWidth : 306)))
                height: Math.max(1, Math.min(canvas.height - 56, 2 * contentMargin + Math.max(1, rows) * grid.cellHeight))
                radius: scaled(22)
                border.color: "#d9ffffff"
                transform: Translate { id: panelLift }

                gradient: Gradient {
                    GradientStop { position: 0; color: "#d9fffdf7" }
                    GradientStop { position: 0.36; color: "#c0f2f5eb" }
                    GradientStop { position: 1; color: "#b2d6e9dd" }
                }

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: panel.radius - 1
                    color: "transparent"
                    border.color: "#4781a491"
                }

                ParallelAnimation {
                    id: pickerIntro

                    NumberAnimation {
                        target: panel
                        property: "scale"
                        from: 0.96
                        to: 1
                        duration: 220
                        easing.type: Easing.OutCubic
                    }

                    NumberAnimation {
                        target: panelLift
                        property: "y"
                        from: 12
                        to: 0
                        duration: 220
                        easing.type: Easing.OutCubic
                    }

                    NumberAnimation {
                        target: panel
                        property: "opacity"
                        from: 0
                        to: 1
                        duration: 170
                        easing.type: Easing.OutQuad
                    }

                    NumberAnimation {
                        target: backdrop
                        property: "opacity"
                        from: 0
                        to: 1
                        duration: 180
                        easing.type: Easing.OutQuad
                    }
                }

                GridView {
                    id: grid
                    anchors.fill: parent
                    anchors.margins: panel.contentMargin
                    cellWidth: Math.floor(width / panel.columns)
                    cellHeight: root.cycling ? panel.scaled(90) : Math.max(124, Math.min(220, Math.round(cellWidth * 0.69)))
                    model: root.pickerWindows
                    clip: true
                    cacheBuffer: 0
                    boundsBehavior: Flickable.StopAtBounds
                    focus: true
                    highlightFollowsCurrentItem: false
                    Keys.onReturnPressed: root.focusWindow(root.pickerWindows[currentIndex] ?? null)
                    Keys.onEnterPressed: root.focusWindow(root.pickerWindows[currentIndex] ?? null)

                    delegate: Item {
                        id: tile
                        required property HyprlandToplevel modelData
                        readonly property string appId: modelData.wayland?.appId || modelData.lastIpcObject.class || ""
                        readonly property DesktopEntry desktop: appId ? DesktopEntries.heuristicLookup(appId) : null
                        readonly property string appName: desktop?.name || appId || "应用窗口"
                        readonly property string iconSource: Quickshell.iconPath(
                            desktop?.icon || appId, true)
                            || Quickshell.iconPath("application-x-executable", true)
                            || "file:///usr/share/icons/Adwaita/scalable/mimetypes/application-x-executable.svg"
                        readonly property bool current: GridView.isCurrentItem

                        width: grid.cellWidth
                        height: grid.cellHeight

                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: panel.scaled(6)
                            radius: panel.scaled(12)
                            color: tile.current ? "#95d3eadd" : hit.containsMouse ? "#59ffffff" : "#36fffdf6"
                            border.width: 1
                            border.color: tile.current ? "#316b53" : "transparent"
                            scale: hit.containsMouse || tile.current ? 1 : 0.98

                            Behavior on scale {
                                NumberAnimation { duration: 140; easing.type: Easing.OutCubic }
                            }

                            Behavior on color {
                                ColorAnimation { duration: 140 }
                            }

                            Behavior on border.color {
                                ColorAnimation { duration: 140 }
                            }

                            Item {
                                anchors.fill: parent
                                anchors.margins: panel.scaled(8)
                                anchors.bottomMargin: root.cycling ? panel.scaled(8) : 34
                                clip: true

                                Loader {
                                    id: preview
                                    anchors.fill: parent
                                    active: overlay.visible && !root.cycling
                                    sourceComponent: ScreencopyView {
                                        captureSource: tile.modelData?.wayland ?? null
                                        live: true
                                    }
                                }

                                IconImage {
                                    anchors.centerIn: parent
                                    implicitSize: root.cycling ? panel.scaled(62) : 42
                                    visible: !preview.item?.hasContent
                                    source: tile.iconSource
                                }
                            }

                            Text {
                                visible: !root.cycling
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                anchors.margins: 10
                                text: tile.modelData.title || tile.appName
                                textFormat: Text.PlainText
                                horizontalAlignment: Text.AlignHCenter
                                font.family: "Inter"
                                elide: Text.ElideRight
                                color: "#22372c"
                                font.pixelSize: 14
                            }

                            MouseArea {
                                id: hit
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.focusWindow(tile.modelData)
                            }
                        }
                    }
                }
            }
        }
    }
}
