pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Wayland

ShellRoot {
    id: root

    readonly property string cacheHome: Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache"

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: panel
            required property ShellScreen modelData

            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            color: "transparent"
            visible: backdrop.status === Image.Ready
            mask: Region {}

            WlrLayershell.layer: WlrLayer.Background
            WlrLayershell.namespace: "startup-wallpaper"
            WlrLayershell.exclusionMode: ExclusionMode.Ignore
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

            Image {
                id: backdrop
                anchors.fill: parent
                asynchronous: true
                fillMode: Image.PreserveAspectCrop
                source: "file://" + (root.cacheHome + "/dms-tray-uniform/startup-" +
                    encodeURIComponent(panel.modelData.name) + ".png").split("/").map(encodeURIComponent).join("/")
            }
        }
    }
}
