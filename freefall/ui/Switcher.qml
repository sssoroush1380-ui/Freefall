import QtQuick

Item {
    id: sw
    property string title
    property string detail
    property bool on: false
    signal toggled(bool value)
    implicitHeight: words.implicitHeight
    activeFocusOnTab: true
    Keys.onSpacePressed: toggled(!on)
    Accessible.role: Accessible.CheckBox
    Accessible.name: title
    Accessible.checked: on
    Column {
        id: words
        anchors { left: parent.left; right: track.left; rightMargin: 20 }
        spacing: 2
        Label { text: sw.title; width: parent.width; font.weight: Font.DemiBold }
        Label { text: sw.detail; width: parent.width; font.pixelSize: 13; color: Theme.soft }
    }
    Rectangle {
        id: track
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        width: 46; height: 26; radius: 13
        color: sw.on ? Theme.coral : "#2AFFFFFF"
        border.width: sw.activeFocus ? 2 : 0
        border.color: Theme.sky
        Behavior on color { ColorAnimation { duration: 180 } }
        Rectangle {
            width: 20; height: 20; radius: 10; y: 3
            x: sw.on ? 23 : 3
            color: "white"
            Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        }
    }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: sw.toggled(!sw.on) }
}
