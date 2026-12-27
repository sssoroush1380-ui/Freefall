import QtQuick
import QtQuick.Window

// The floating assistant. It never takes focus from your app unless you click to type.
Window {
    id: bar
    objectName: "bar"
    property bool typing: false
    readonly property bool asking: app.state === "asking"
    readonly property bool working: app.state === "thinking" || app.state === "acting"
    readonly property int pad: 18
    width: 640
    height: body.height + pad * 2
    property var anchor: ({x: 0, y: 0, down: true})
    function place() { x = anchor.x - width / 2; y = anchor.down ? anchor.y : anchor.y - height }
    function anchorAgain() { if (!moving) { anchor = app.barAnchor(width / 2); place() } }
    property bool moving: false
    Component.onCompleted: { seen = app.barPlace; anchorAgain() }
    onHeightChanged: if (!moving) place()   // longer answers grow away from the edge of the screen
    Connections { target: app; function onChanged() { if (bar.seen !== app.barPlace) { bar.seen = app.barPlace; bar.anchorAgain() } } }
    property string seen

    // Anything on the bar that isn't a button can be used to drag it. A press without movement is a click.
    component Grip: MouseArea {
        property point from
        property point corner
        signal tapped()
        hoverEnabled: true
        onPressed: { from = app.pointer(); corner = Qt.point(bar.x, bar.y) }
        onPositionChanged: {
            if (!pressed) return
            const p = app.pointer()
            if (!bar.moving && Math.abs(p.x - from.x) + Math.abs(p.y - from.y) < 7) return
            bar.moving = true
            bar.x = corner.x + p.x - from.x
            bar.y = corner.y + p.y - from.y
        }
        onReleased: {
            if (!bar.moving) { tapped(); return }
            app.barMoved(bar.x + bar.width / 2, bar.y, bar.y + bar.height)
            bar.moving = false
            bar.anchorAgain()
        }
    }
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint
           | (typing ? 0 : Qt.WindowDoesNotAcceptFocus)
    title: "Freefall"

    function beginTyping() { app.rememberWindow(); typing = true; requestActivate(); field.forceActiveFocus() }
    function endTyping() { if (typing) { typing = false; field.text = ""; app.restoreWindow() } }
    onActiveChanged: if (!active && typing) { typing = false; field.text = "" }

    Repeater {   // soft shadow
        model: 9
        Rectangle {
            required property int index
            anchors.fill: body
            anchors.margins: -index * 1.8
            anchors.topMargin: -index * 1.8 + 5
            anchors.bottomMargin: -index * 1.8 - 3
            radius: body.radius + index * 1.8
            color: Qt.rgba(0.01, 0.02, 0.08, 0.05)
        }
    }

    Rectangle {
        id: body
        x: bar.pad; y: bar.pad
        width: bar.width - bar.pad * 2
        height: Math.max(72, middle.implicitHeight + 32)
        radius: Math.min(36, height / 2)
        gradient: Gradient {
            GradientStop { position: 0; color: "#F51C2647" }
            GradientStop { position: 1; color: "#F50B1127" }
        }
        border.color: bar.asking ? Theme.gold : "#30FFFFFF"
        Behavior on border.color { ColorAnimation { duration: 300 } }
        Grip { anchors.fill: parent; cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor }

        Orb {
            id: orb
            x: 11; anchors.verticalCenter: parent.verticalCenter
            width: 50; height: 50
            level: app.level
            opacity: app.muted ? 0.4 : 1
            Behavior on opacity { NumberAnimation { duration: 250 } }
            mood: app.state === "listening" ? "listening" : bar.working || app.state === "loading" ? "working"
                  : bar.asking ? "asking" : "idle"
            scale: orbArea.containsMouse ? 1.07 : 1
            Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
            Accessible.role: Accessible.Button
            Accessible.name: app.alwaysListen ? (app.muted ? "Resume listening" : "Pause listening") : "Talk"
            Grip {
                id: orbArea
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onTapped: { bar.endTyping(); app.tap() }
            }
        }

        Column {
            id: middle
            anchors { left: orb.right; leftMargin: 14; right: side.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 10
            Item {
                width: parent.width
                height: bar.typing ? 24 : caption.implicitHeight
                Label {
                    id: caption
                    visible: !bar.typing
                    width: parent.width
                    text: app.caption
                    font.pixelSize: 15
                    maximumLineCount: app.answering ? 18 : 5
                    elide: Text.ElideRight
                    color: app.resting ? Theme.soft : Theme.text
                    onTextChanged: appear.restart()
                    NumberAnimation { id: appear; target: caption; property: "opacity"; from: 0.2; to: 1; duration: 260 }
                    Grip {
                        anchors.fill: parent
                        cursorShape: bar.working ? Qt.OpenHandCursor : Qt.IBeamCursor
                        onTapped: if (!bar.working) bar.beginTyping()
                    }
                }
                TextInput {
                    id: field
                    visible: bar.typing
                    anchors.fill: parent
                    verticalAlignment: TextInput.AlignVCenter
                    color: Theme.text
                    font.family: Theme.font; font.pixelSize: 15
                    selectionColor: Theme.coral
                    clip: true
                    Accessible.name: "Command"
                    Keys.onEscapePressed: bar.endTyping()
                    onAccepted: { const t = text; bar.endTyping(); app.submit(t) }
                    Label {
                        visible: !field.text
                        anchors.verticalCenter: parent.verticalCenter
                        text: "What should I do?"; font.pixelSize: 15; color: "#8A96BC"
                    }
                }
            }
            Row {
                visible: bar.asking && !bar.typing
                spacing: 8
                Pill { text: app.yesNo ? "Yes, do it" : "Reply"; primary: true
                       onClicked: app.yesNo ? app.answer(true) : bar.beginTyping() }
                Pill { text: app.yesNo ? "No" : "Skip"; onClicked: app.answer(false) }
            }
        }

        Row {
            id: side
            anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
            spacing: 8
            Pill { visible: app.answering && !bar.working; text: "Copy"; onClicked: app.copyAnswer() }
            Pill { visible: bar.working; text: "Stop"; onClicked: app.stop() }
            Rectangle {
                visible: !bar.working && !bar.asking && !bar.typing && !app.answering
                width: modeText.implicitWidth + 34; height: 30; radius: 15
                color: modeArea.containsMouse ? "#2AFFFFFF" : "#14FFFFFF"
                Rectangle {
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 7; height: 7; radius: 4
                    color: app.dictating ? Theme.coral : app.mode === "online" ? Theme.sky : Theme.good
                }
                Label {
                    id: modeText
                    x: 25; anchors.verticalCenter: parent.verticalCenter
                    text: app.dictating ? "Dictating" : app.mode === "online" ? "Online" : "Offline"
                    font.pixelSize: 12; font.weight: Font.DemiBold; wrapMode: Text.NoWrap
                }
                MouseArea {
                    id: modeArea
                    anchors.fill: parent; hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: app.dictating ? app.submit("stop dictation") : app.setMode(app.mode === "online" ? "offline" : "online")
                }
            }
            Rectangle {
                visible: !bar.working && !bar.asking && !bar.typing
                width: 30; height: 30; radius: 15
                color: gear.containsMouse ? "#2AFFFFFF" : "#14FFFFFF"
                Accessible.role: Accessible.Button
                Accessible.name: "Settings"
                Column {
                    anchors.centerIn: parent; spacing: 4
                    Repeater { model: 2; Rectangle {
                        required property int index
                        width: 13; height: 1.6; radius: 1; color: Theme.text
                        Rectangle { x: parent.index ? 2 : 7; y: -1.7; width: 5; height: 5; radius: 3; color: Theme.gold } } }
                }
                MouseArea { id: gear; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: app.openHome() }
            }
            Rectangle {   // always a way out
                visible: !bar.working && !bar.asking
                width: 30; height: 30; radius: 15
                color: leave.containsMouse ? Theme.coral : "#14FFFFFF"
                Accessible.role: Accessible.Button
                Accessible.name: "Quit Freefall"
                Behavior on color { ColorAnimation { duration: 140 } }
                Repeater { model: [45, -45]; Rectangle { required property int modelData; anchors.centerIn: parent
                    width: 13; height: 1.8; radius: 1; color: leave.containsMouse ? Theme.ink : Theme.text; rotation: modelData } }
                MouseArea { id: leave; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: app.quitApp() }
            }
        }
    }
}
