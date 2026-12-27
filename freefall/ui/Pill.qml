import QtQuick

// A button. primary: the one thing to do next.
Rectangle {
    id: pill
    property string text
    property bool primary: false
    signal clicked()
    implicitWidth: caption.implicitWidth + 36
    implicitHeight: 38
    radius: height / 2
    opacity: enabled ? 1 : 0.45
    color: primary ? (area.containsMouse ? "#FFFFFF" : Theme.gold) : (area.containsMouse ? "#2EFFFFFF" : "#17FFFFFF")
    border.color: activeFocus ? Theme.sky : primary ? "transparent" : Theme.line
    border.width: activeFocus ? 2 : 1
    scale: area.pressed ? 0.96 : 1
    activeFocusOnTab: true
    Behavior on color { ColorAnimation { duration: 140 } }
    Behavior on scale { NumberAnimation { duration: 90 } }
    Keys.onReturnPressed: clicked()
    Keys.onSpacePressed: clicked()
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: clicked()
    Label {
        id: caption
        anchors.centerIn: parent
        text: pill.text
        wrapMode: Text.NoWrap
        font.weight: Font.DemiBold
        color: pill.primary ? Theme.ink : Theme.text
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: pill.clicked()
    }
}
