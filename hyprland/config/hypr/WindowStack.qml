pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Widgets

Item {
    id: stack

    required property list<HyprlandToplevel> windows
    required property int selectedIndex
    required property int cyclePosition

    readonly property real cardWidth: Math.min(width * 0.51, height * 0.9, 940)
    readonly property real cardHeight: Math.min(cardWidth * 0.72, height * 0.46)
    readonly property int lastDepth: Math.max(0, Math.min(windows.length - 1, 5))
    readonly property real horizontalSpan: Math.min(cardWidth * 0.31 * lastDepth, width * 0.44)
    readonly property real verticalSpan: Math.min(cardHeight * 0.27 * lastDepth, height * 0.25)
    readonly property real farScale: scaleAtDepth(Math.max(1, lastDepth))
    readonly property real wrapOffset: 0.78
    property real position: cyclePosition

    function scaleAtDepth(depth: real): real {
        return 1 / (1 + 0.29 * depth);
    }

    Behavior on position {
        SmoothedAnimation { velocity: 10; maximumEasingTime: 85 }
    }

    Repeater {
        model: stack.windows

        delegate: Loader {
            id: slot
            required property HyprlandToplevel modelData
            required property int index

            readonly property real depth: {
                const count = stack.windows.length;
                if (count < 2)
                    return 0;
                // Wrap a fading front card behind the last slot without reversing the whole stack.
                const shifted = index - stack.position + stack.wrapOffset;
                return (shifted % count + count) % count - stack.wrapOffset;
            }
            readonly property bool selected: index === stack.selectedIndex
            readonly property var windowSize: modelData.lastIpcObject?.size
            readonly property real aspect: windowSize?.[0] > 0 && windowSize?.[1] > 0
                ? windowSize[0] / windowSize[1] : 1.6
            readonly property real tailFade: 1 - stack.wrapOffset
            // The card and its position converge toward the same vanishing point.
            readonly property real retreat: (1 - scale) / (1 - stack.farScale)

            active: stack.selectedIndex >= 0 && depth <= stack.lastDepth + 1
            width: Math.min(stack.cardWidth, stack.cardHeight * aspect)
            height: width / aspect + 34
            anchors.centerIn: parent
            anchors.horizontalCenterOffset: (0.5 - retreat) * stack.horizontalSpan
            anchors.verticalCenterOffset: (0.5 - retreat) * stack.verticalSpan
            z: -depth
            scale: stack.scaleAtDepth(depth)
            opacity: Math.max(0, Math.min(1, (depth + stack.wrapOffset) * 2,
                (stack.lastDepth + tailFade - depth) / tailFade))

            transform: [
                Rotation {
                    origin.x: slot.width / 2
                    origin.y: slot.height * 0.35
                    axis { x: 0; y: 1; z: 0 }
                    angle: 34
                    distanceToPlane: Math.max(1, slot.width * 2.8 / slot.scale)
                },
                Rotation {
                    origin.x: slot.width / 2
                    origin.y: slot.height / 2
                    axis { x: 1; y: 0; z: 0 }
                    angle: -5
                }
            ]

            sourceComponent: Rectangle {
                id: card
                readonly property string appId: slot.modelData.wayland?.appId || slot.modelData.lastIpcObject?.class || ""
                readonly property DesktopEntry desktop: appId ? DesktopEntries.heuristicLookup(appId) : null
                readonly property string appName: desktop?.name || appId || "应用窗口"
                readonly property string iconSource: Quickshell.iconPath(desktop?.icon || appId, true)
                    || Quickshell.iconPath("application-x-executable", true)
                readonly property int ringWidth: slot.selected ? 2 : 1

                radius: 16
                color: "#14211e"
                antialiasing: true

                ClippingRectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: card.radius - 1
                    color: card.color

                    Item {
                        anchors.fill: parent
                        anchors.margins: card.ringWidth + 1

                        Item {
                            anchors.top: parent.top
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: caption.top

                            ScreencopyView {
                                id: preview
                                anchors.centerIn: parent
                                readonly property real aspect: hasContent && sourceSize.height > 0
                                    ? sourceSize.width / sourceSize.height : 1
                                width: Math.min(parent.width, parent.height * aspect)
                                height: width / aspect
                                captureSource: slot.modelData.wayland
                                // A static capture keeps content visible while cards animate.
                                live: false
                            }

                            IconImage {
                                anchors.centerIn: parent
                                implicitSize: 64
                                visible: !preview.hasContent
                                source: card.iconSource
                            }
                        }

                        Rectangle {
                            id: caption
                            anchors.bottom: parent.bottom
                            width: parent.width
                            height: 30
                            color: slot.selected ? "#274239" : "#20312b"

                            Text {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                verticalAlignment: Text.AlignVCenter
                                horizontalAlignment: Text.AlignHCenter
                                text: slot.modelData.title || card.appName
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: "#ecf4ef"
                                font.family: "Inter"
                                font.pixelSize: 14
                            }
                        }
                    }

                    Rectangle {
                        anchors.fill: parent
                        color: "#3b07110e"
                        opacity: Math.max(0, Math.min(0.8, slot.depth * 0.19))
                    }
                }

                // Render the outline as geometry so antialiasing follows the perspective transform.
                Rectangle {
                    anchors.fill: parent
                    radius: card.radius
                    color: "transparent"
                    antialiasing: true
                    border.color: slot.selected ? "#9cd5bb" : "#657e72"
                    border.width: card.ringWidth
                    border.pixelAligned: false
                }
            }
        }
    }
}
