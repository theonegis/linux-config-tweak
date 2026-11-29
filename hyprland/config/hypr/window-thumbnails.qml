pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Widgets

ShellRoot {
    id: root

    property bool cycling: false
    property string startingAddress: ""
    property int steps: 0

    function showPicker(animate: bool): void {
        if (!animate) {
            pickerIntro.stop();
            panel.scale = 1;
            panel.opacity = 1;
        }
        if (!overlay.visible) {
            overlay.visible = true;
            if (animate)
                pickerIntro.restart();
        }
        grid.forceActiveFocus();
    }

    function hidePicker(): void {
        cycling = false;
        overlay.visible = false;
        pickerIntro.stop();
    }

    function selectedIndex(): int {
        const count = windows.length;
        if (!count)
            return -1;
        const start = Math.max(0, windows.findIndex(window => window.address === startingAddress));
        return ((start + steps) % count + count) % count;
    }

    function updateSelection(): void {
        if (!cycling)
            return;
        const index = selectedIndex();
        grid.currentIndex = index;
        if (index >= 0 && index < grid.count)
            grid.positionViewAtIndex(index, GridView.Contain);
    }

    function step(direction: int): void {
        if (!cycling) {
            startingAddress = Hyprland.activeToplevel?.address ?? "";
            steps = 0;
            cycling = true;
        }
        steps += direction;
        showPicker(false);
        updateSelection();
    }

    function confirmSelection(): void {
        if (!cycling)
            return;
        const window = windows[selectedIndex()] ?? null;
        hidePicker();
        if (window)
            focusWindow(window);
    }

    function isAvailable(window: HyprlandToplevel): bool {
        const info = window.lastIpcObject;
        const workspace = info?.workspace?.name ?? window.workspace?.name ?? "";
        return info?.mapped === true && info.minimized !== true && !window.wayland?.minimized
            && !workspace.startsWith("special:minimized-");
    }

    function focusWindow(window: HyprlandToplevel): void {
        if (!window || !isAvailable(window))
            return;

        const address = (window.address.startsWith("0x") ? "" : "0x") + window.address;
        if (!/^0x[\da-f]+$/i.test(address))
            return;

        hidePicker();
        Quickshell.execDetached(["hyprctl", "eval", `require("window-actions").activate("address:${address}")`]);
    }

    readonly property list<HyprlandToplevel> windows: Hyprland.toplevels.values.filter(window => root.isAvailable(window)).sort((a, b) => {
        const first = a.lastIpcObject.focusHistoryID ?? -1;
        const second = b.lastIpcObject.focusHistoryID ?? -1;
        return (first < 0 ? Number.MAX_SAFE_INTEGER : first) - (second < 0 ? Number.MAX_SAFE_INTEGER : second);
    })
    onWindowsChanged: Qt.callLater(root.updateSelection)

    Component.onCompleted: Hyprland.refreshToplevels()

    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (["activewindowv2", "closewindow", "openwindow", "movewindowv2"].includes(event.name))
                Hyprland.refreshToplevels();
        }
    }

    IpcHandler {
        target: "windows"
        function prepare(): void { Hyprland.refreshToplevels(); }
        function open(): void {
            root.cycling = false;
            root.showPicker(true);
        }
        function next(): void { root.step(1); }
        function previous(): void { root.step(-1); }
        function confirm(): void { root.confirmSelection(); }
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
                anchors.fill: parent
                color: "#a61b2028"

                MouseArea {
                    id: dismiss
                    anchors.fill: parent
                    onClicked: mouse => {
                        const position = panel.mapFromItem(dismiss, mouse.x, mouse.y);
                        if (!panel.contains(position))
                            root.hidePicker();
                    }
                }
            }

            Rectangle {
                id: panel
                readonly property int columns: Math.max(1, Math.min(4, Math.floor((canvas.width - 76) / 258), root.windows.length))
                readonly property int rows: Math.ceil(root.windows.length / columns)

                anchors.centerIn: parent
                width: Math.max(1, Math.min(canvas.width - 56, 40 + columns * 306))
                height: Math.max(1, Math.min(canvas.height - 56, 40 + Math.max(1, rows) * grid.cellHeight))
                radius: 22
                color: "#202833"
                border.color: "#68768a"

                ParallelAnimation {
                    id: pickerIntro

                    NumberAnimation {
                        target: panel
                        property: "scale"
                        from: 0.95
                        to: 1
                        duration: 200
                        easing.type: Easing.OutCubic
                    }

                    NumberAnimation {
                        target: panel
                        property: "opacity"
                        from: 0
                        to: 1
                        duration: 150
                        easing.type: Easing.OutQuad
                    }
                }

                Text {
                    anchors.centerIn: parent
                    visible: grid.count === 0
                    text: "没有未最小化的窗口"
                    color: "#bfcbdc"
                    font.pixelSize: 16
                }

                GridView {
                    id: grid
                    anchors.fill: parent
                    anchors.margins: 20
                    cellWidth: Math.floor(width / panel.columns)
                    cellHeight: Math.max(124, Math.min(220, Math.round(cellWidth * 0.69)))
                    model: root.windows
                    clip: true
                    cacheBuffer: 0
                    boundsBehavior: Flickable.StopAtBounds
                    focus: true
                    highlightFollowsCurrentItem: false
                    Keys.onReturnPressed: root.focusWindow(root.windows[currentIndex] ?? null)
                    Keys.onEnterPressed: root.focusWindow(root.windows[currentIndex] ?? null)

                    delegate: Item {
                        id: tile
                        required property HyprlandToplevel modelData
                        readonly property string appId: modelData.wayland?.appId || modelData.lastIpcObject.class || ""
                        readonly property DesktopEntry desktop: appId ? DesktopEntries.heuristicLookup(appId) : null
                        readonly property string appName: desktop?.name || appId || "应用窗口"
                        readonly property bool current: GridView.isCurrentItem

                        width: grid.cellWidth
                        height: grid.cellHeight

                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 6
                            radius: 12
                            color: hit.containsMouse || tile.current ? "#36465d" : "#293443"
                            border.width: hit.containsMouse || tile.current ? 2 : 1
                            border.color: hit.containsMouse || tile.current ? "#9abbeb" : "#516178"
                            scale: hit.containsMouse || tile.current ? 1 : 0.97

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
                                anchors.margins: 8
                                anchors.bottomMargin: 34
                                clip: true

                                ScreencopyView {
                                    id: preview
                                    anchors.fill: parent
                                    captureSource: overlay.visible ? tile.modelData.wayland : null
                                    live: true
                                }

                                IconImage {
                                    anchors.centerIn: parent
                                    implicitSize: 42
                                    visible: !preview.hasContent
                                    source: Quickshell.iconPath(tile.desktop?.icon || "application-x-executable", "application-x-executable")
                                }
                            }

                            Text {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                anchors.margins: 10
                                text: tile.modelData.title || tile.appName
                                textFormat: Text.PlainText
                                horizontalAlignment: Text.AlignHCenter
                                font.family: "Inter"
                                elide: Text.ElideRight
                                color: "#f6f8fc"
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
