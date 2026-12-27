pragma Singleton
import QtQuick

QtObject {
    readonly property color ink: "#0A1024"
    readonly property color panel: "#121A35"
    readonly property color raised: "#1A2444"
    readonly property color line: "#24FFFFFF"
    readonly property color text: "#F4F6FF"
    readonly property color soft: "#A9B4D6"
    readonly property color coral: "#FF8A6B"
    readonly property color gold: "#FFC978"
    readonly property color sky: "#7CC0FF"
    readonly property color good: "#7FE0B0"
    readonly property string font: app.fontFamily
    readonly property bool reducedMotion: app.reducedMotion
}
