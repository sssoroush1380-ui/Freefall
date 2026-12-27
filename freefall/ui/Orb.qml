import QtQuick

Item {
    id: orb
    property string mood: "idle"      // idle, listening, working, asking
    property real level: 0
    readonly property bool still: Theme.reducedMotion

    ShaderEffect {
        id: sky
        anchors.centerIn: parent
        width: parent.width / 0.80; height: width
        fragmentShader: "orb.frag.qsb"
        property real time: 0
        property real fall: 0
        property real speed: orb.mood === "working" ? 1 : 0
        property real level: orb.mood === "listening" ? Math.max(0.12, orb.level) : 0
        property real warm: orb.mood === "asking" ? 1 : orb.mood === "listening" ? 0.45 : 0
        Behavior on speed { NumberAnimation { duration: 700; easing.type: Easing.InOutCubic } }
        Behavior on level { NumberAnimation { duration: 90 } }
        Behavior on warm { NumberAnimation { duration: 600; easing.type: Easing.InOutCubic } }
        FrameAnimation {
            running: orb.visible && !orb.still
            onTriggered: {
                const dt = Math.min(frameTime, 0.05)
                sky.time += dt
                sky.fall += dt * (0.10 + 2.6 * sky.speed)
            }
        }
    }
}
