import QtQuick
import QtQuick.Window
import QtQuick.Shapes

// Drawn over everything and transparent to clicks: horizon glow, the agent's pointer, and what it is about to touch.
Window {
    id: over
    objectName: "overlay"
    property bool active: app.state === "thinking" || app.state === "acting" || app.state === "asking"
    property var target: app.target          // {x, y, w, h} in this window's coordinates, or null
    property bool showing: app.actionType === "show"
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
           | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
    title: "Freefall overlay"

    // A thin horizon around the screen: the sign that something other than you is in control.
    Item {
        anchors.fill: parent
        opacity: over.active ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 500 } }
        component Edge: Rectangle {
            property bool warm: true
            gradient: Gradient {
                GradientStop { position: 0; color: warm ? "#00FF8A6B" : "#5A7CC0FF" }
                GradientStop { position: 1; color: warm ? "#66FF9A6B" : "#007CC0FF" }
            }
        }
        Edge { width: parent.width; height: 26; warm: false }
        Edge { width: parent.width; height: 46; anchors.bottom: parent.bottom }
        Rectangle {
            anchors.fill: parent; color: "transparent"; border.width: 2; border.color: "#80FFB27A"
            SequentialAnimation on opacity {
                running: over.active && !Theme.reducedMotion; loops: Animation.Infinite
                NumberAnimation { to: 0.35; duration: 1100; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 1100; easing.type: Easing.InOutSine }
            }
        }
    }

    Rectangle {   // what it is touching
        visible: over.active && !!over.target && over.target.w > 0
        property var t: over.target ?? ({x: 0, y: 0, w: 0, h: 0})
        x: t.x - 5; y: t.y - 5; width: t.w + 10; height: t.h + 10
        radius: 9; color: over.showing ? "#22FFC978" : "#14FFFFFF"
        border.width: over.showing ? 3 : 2; border.color: Theme.gold
    }

    Repeater {   // "show numbers"
        model: app.numbers
        Rectangle {
            id: chip
            required property var modelData
            required property int index
            x: Math.max(0, modelData.x - 4); y: Math.max(0, modelData.y - 6)
            width: tag.implicitWidth + 12; height: 19; radius: 9.5
            color: Theme.gold; border.color: "#CC0A1024"; border.width: 1.5
            Label { id: tag; anchors.centerIn: parent; text: chip.index + 1; color: Theme.ink; font.pixelSize: 12; font.weight: Font.Bold }
        }
    }

    Item {   // the agent's own pointer
        id: pointer
        visible: opacity > 0
        opacity: over.active && !!over.target ? 1 : 0
        x: over.target ? over.target.cx : over.width / 2
        y: over.target ? over.target.cy : over.height / 2
        Behavior on x { NumberAnimation { duration: Theme.reducedMotion ? 0 : 200; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: Theme.reducedMotion ? 0 : 200; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: 200 } }

        Rectangle {
            id: ripple
            anchors.centerIn: arrowTip
            width: 60; height: 60; radius: 30; opacity: 0
            color: "transparent"; border.width: 3; border.color: Theme.coral
            ParallelAnimation {
                id: rippleRun
                NumberAnimation { target: ripple; property: "scale"; from: 0.2; to: 1.1; duration: 520; easing.type: Easing.OutCubic }
                NumberAnimation { target: ripple; property: "opacity"; from: 0.9; to: 0; duration: 520 }
            }
            Connections { target: app; function onActed() { rippleRun.restart() } }
        }
        Item { id: arrowTip; width: 1; height: 1 }
        Shape {
            width: 26; height: 30
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "white"; strokeWidth: 2.2; joinStyle: ShapePath.RoundJoin
                fillGradient: LinearGradient {
                    x1: 0; y1: 0; x2: 16; y2: 24
                    GradientStop { position: 0; color: "#FFC978" }
                    GradientStop { position: 1; color: "#FF6F5E" }
                }
                PathSvg { path: "M1 1 L22 11 L12.5 14.5 L8.5 24 Z" }
            }
        }
        Rectangle {
            readonly property bool flip: pointer.x + width + 40 > over.width
            readonly property bool above: pointer.y + 70 > over.height
            x: flip ? -width - 6 : 22; y: above ? -height - 8 : 24
            width: Math.min(note.implicitWidth + 26, 340); height: note.height + 14; radius: 15
            color: "#F2141C38"; border.color: "#40FFFFFF"
            visible: note.text !== ""
            Label { id: note; x: 13; y: 7; width: Math.min(implicitWidth, 314); text: app.actionText
                    font.pixelSize: 13; font.weight: Font.DemiBold }
        }
    }
}
