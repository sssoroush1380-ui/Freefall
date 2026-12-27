import QtQuick

// A row of options with one chosen: model is [{value, label}].
Rectangle {
    id: choice
    property var model: []
    property var value
    signal chosen(var value)
    implicitWidth: row.implicitWidth + 8
    implicitHeight: 40
    radius: 20
    color: "#14FFFFFF"
    Row {
        id: row
        anchors.centerIn: parent
        Repeater {
            model: choice.model
            Rectangle {
                id: option
                required property var modelData
                readonly property bool on: modelData.value === choice.value
                width: name.implicitWidth + 30; height: 32; radius: 16
                color: on ? Theme.text : hover.containsMouse ? "#1CFFFFFF" : "transparent"
                border.width: activeFocus ? 2 : 0
                border.color: Theme.sky
                activeFocusOnTab: true
                Behavior on color { ColorAnimation { duration: 160 } }
                Keys.onReturnPressed: choice.chosen(modelData.value)
                Keys.onSpacePressed: choice.chosen(modelData.value)
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label
                Accessible.checked: on
                Label {
                    id: name
                    anchors.centerIn: parent
                    text: option.modelData.label
                    wrapMode: Text.NoWrap
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    color: option.on ? Theme.ink : Theme.soft
                }
                MouseArea {
                    id: hover
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: choice.chosen(option.modelData.value)
                }
            }
        }
    }
}
