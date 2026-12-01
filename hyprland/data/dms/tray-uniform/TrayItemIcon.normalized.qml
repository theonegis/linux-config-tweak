import QtQuick
import QtQuick.Effects
import TrayArtwork 1.0
import Quickshell
import Quickshell.Io
import Quickshell.Widgets
import qs.Common
import qs.DCommon.Widgets

Item {
    id: root

    property var tray: null
    property var trayItem: null
    property string source: ""
    property real iconSize: tray ? tray.trayIconSize : 16
    property bool iconTintEnabled: tray ? tray.trayIconTintEnabled : false
    property real iconSaturation: tray ? tray.trayIconSaturation : 0
    property real iconColorization: tray ? tray.trayIconColorization : 0
    property color iconTintColor: tray ? tray.trayIconTintColor : "transparent"
    property color fallbackTextColor: tray ? (tray.trayTextColor ?? Theme.widgetTextColor) : Theme.widgetTextColor
    property real fallbackTextSize: 10
    property string fallbackSource: ""
    property bool hasImage: false
    readonly property bool inputMethodCapsule: tray?.inputMethodOnly ?? false
    readonly property bool isFcitx: trayItem?.id === "Fcitx"
    property string inputMethod: ""
    property string wowTypeMode: ""
    readonly property string inputGlyph: {
        if (!isFcitx)
            return "";
        const title = trayItem?.tooltipTitle ?? "";
        const method = inputMethod || (/wowtype/i.test(title) ? "wowtype"
            : /english \(us\)|英语[（(]美国[）)]/i.test(title) ? "keyboard-us" : "");
        if (method === "keyboard-us")
            return "美";
        if (method === "wowtype" && wowTypeMode === "zh")
            return "中";
        if (method === "wowtype" && wowTypeMode === "en")
            return "英";
        return "";
    }

    Process {
        running: root.isFcitx && root.visible
        command: ["/usr/bin/python3", (Quickshell.env("XDG_DATA_HOME") || Quickshell.env("HOME") + "/.local/share") + "/dms/tray-uniform/wowtype-mode.py"]
        stdout: SplitParser {
            onRead: line => {
                const [method, mode] = JSON.parse(line);
                root.inputMethod = method;
                root.wowTypeMode = mode;
            }
        }
        onExited: {
            root.inputMethod = "";
            root.wowTypeMode = "";
        }
    }

    onSourceChanged: fallbackSource = ""

    property rect artworkBounds: Qt.rect(0, 0, 0, 0)
    property string measuredSource: ""
    property string pendingSource: ""
    readonly property real artworkExtent: Math.max(artworkBounds.width, artworkBounds.height)
    readonly property real artworkScale: artworkExtent > 0 ? 1 / artworkExtent : 1

    onVisibleChanged: Qt.callLater(measureArtwork)
    onInputGlyphChanged: {
        if (!inputGlyph)
            Qt.callLater(measureArtwork);
    }

    ArtworkBounds { id: analyzer }

    function measureArtwork() {
        const source = String(iconImg.source);
        if (!visible || inputMethodCapsule || inputGlyph || iconImg.status !== Image.Ready || !source || source === measuredSource || source === pendingSource)
            return;

        pendingSource = source;
        if (!iconImg.grabToImage(result => {
            if (pendingSource === source)
                pendingSource = "";
            if (String(iconImg.source) !== source || iconImg.status !== Image.Ready)
                return;
            artworkBounds = analyzer.measure(result.image);
            measuredSource = source;
        }, Qt.size(64, 64))) {
            pendingSource = "";
        }
    }

    Item {
        anchors.centerIn: parent
        visible: !root.inputMethodCapsule && !root.inputGlyph
        anchors.alignWhenCentered: false
        anchors.horizontalCenterOffset: root.artworkExtent > 0
            ? (0.5 - root.artworkBounds.x - root.artworkBounds.width / 2) * width * scale : 0
        anchors.verticalCenterOffset: root.artworkExtent > 0
            ? (0.5 - root.artworkBounds.y - root.artworkBounds.height / 2) * height * scale : 0
        width: root.iconSize
        height: root.iconSize
        scale: root.artworkScale

        layer.enabled: root.iconTintEnabled
        layer.effect: MultiEffect {
            saturation: root.iconSaturation
            colorization: root.iconColorization
            colorizationColor: root.iconTintColor
        }

        IconImage {
            id: iconImg
            anchors.fill: parent
            source: root.fallbackSource || root.source
            asynchronous: true
            // Pixmap-backed items get a new URL on every icon update; keep the old frame instead of flashing the fallback.
            backer.retainWhileLoading: true
            backer.sourceSize: Qt.size(64, 64)
            onSourceChanged: Qt.callLater(root.measureArtwork)
            Component.onCompleted: Qt.callLater(root.measureArtwork)
            onStatusChanged: {
                if (status === Image.Ready)
                    Qt.callLater(root.measureArtwork);
                if (status !== Image.Loading)
                    root.hasImage = status === Image.Ready;
                if (status !== Image.Error || root.fallbackSource)
                    return;
                const requested = root.source;
                TrayMenuManager.resolveIconFallback(root.trayItem?.icon, url => {
                    if (root.source !== requested)
                        return;
                    root.fallbackSource = url;
                });
            }
            smooth: true
            mipmap: true
            visible: status === Image.Ready || (status === Image.Loading && root.hasImage)
        }
    }

    Rectangle {
        anchors.centerIn: parent
        anchors.alignWhenCentered: false
        visible: !root.inputMethodCapsule && !!root.inputGlyph
        width: root.iconSize
        height: root.iconSize
        radius: width * 0.24
        color: Theme.primary

        Text {
            anchors.centerIn: parent
            anchors.alignWhenCentered: false
            text: root.inputGlyph
            font.family: "Sarasa UI SC"
            font.pixelSize: Math.max(1, Math.round(root.iconSize * 0.76))
            font.bold: true
            color: Theme.primaryText
        }
    }

    Text {
        anchors.centerIn: parent
        visible: root.inputMethodCapsule && !!root.inputGlyph
        text: root.inputGlyph
        font.family: "Sarasa UI SC"
        font.pixelSize: Math.max(1, Math.round(root.iconSize * 0.85))
        font.weight: Font.DemiBold
        color: Theme.widgetIconColor
    }

    DIcon {
        anchors.centerIn: parent
        visible: root.inputMethodCapsule && !root.inputGlyph
        name: "keyboard"
        size: root.iconSize
        color: Theme.widgetIconColor
    }

    StyledText {
        anchors.centerIn: parent
        visible: !root.inputMethodCapsule && !root.inputGlyph && !iconImg.visible
        text: {
            const itemId = root.trayItem?.id || "";
            if (!itemId)
                return "?";
            return itemId.charAt(0).toUpperCase();
        }
        font.pixelSize: root.fallbackTextSize
        color: root.fallbackTextColor
    }
}
