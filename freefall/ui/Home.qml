import QtQuick
import QtQuick.Window

// Welcome and settings in one place.
Window {
    id: home
    objectName: "home"
    width: 980; height: 700
    minimumWidth: 860; minimumHeight: 600
    color: Theme.ink
    title: "Freefall"
    property string page: "pc"
    readonly property bool offline: app.mode === "offline"
    readonly property bool have: (app.pc.installed || []).length > 0
    readonly property bool chosenHere: (app.pc.installed || []).includes(app.offlineModel)

    component Heading: Label { font.pixelSize: 30; font.weight: Font.Bold; width: parent?.width ?? 0; lineHeight: 1.05 }
    component Body: Label { color: Theme.soft; font.pixelSize: 15; width: parent?.width ?? 0 }
    component Section: Label { font.pixelSize: 16; font.weight: Font.DemiBold; topPadding: 10 }

    // Left: the sky
    Rectangle {
        id: left
        width: 300; height: parent.height
        gradient: Gradient {
            GradientStop { position: 0; color: "#0E1738" }
            GradientStop { position: 0.55; color: "#2B4A9A" }
            GradientStop { position: 0.82; color: "#E8806F" }
            GradientStop { position: 1; color: "#FFC27A" }
        }
        Orb { id: hero; width: 168; height: 168; x: (parent.width - width) / 2; y: 62
              mood: app.busy ? "working" : app.state === "listening" ? "listening" : "idle"; level: app.level }
        Label { anchors.horizontalCenter: parent.horizontalCenter; y: 262; text: "Freefall"; font.pixelSize: 32; font.weight: Font.Bold }
        Column {
            x: 24; y: 330; width: parent.width - 48; spacing: 4
            Repeater {
                model: [{id: "pc", name: "This PC"}, {id: "brain", name: "Brain"}, {id: "voice", name: "Voice"}, {id: "look", name: "The bar"}, {id: "tips", name: "What to say"}]
                Rectangle {
                    id: tab
                    required property var modelData
                    readonly property bool on: home.page === modelData.id
                    width: parent.width; height: 42; radius: 14
                    color: on ? "#3BFFFFFF" : nav.containsMouse ? "#1EFFFFFF" : "transparent"
                    border.width: activeFocus ? 2 : 0; border.color: "white"
                    activeFocusOnTab: true
                    Keys.onReturnPressed: home.page = modelData.id
                    Keys.onSpacePressed: home.page = modelData.id
                    Accessible.role: Accessible.PageTab
                    Accessible.name: modelData.name
                    Behavior on color { ColorAnimation { duration: 150 } }
                    Label { x: 16; anchors.verticalCenter: parent.verticalCenter; text: tab.modelData.name; font.pixelSize: 15
                            font.weight: tab.on ? Font.DemiBold : Font.Normal }
                    MouseArea { id: nav; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: home.page = tab.modelData.id }
                }
            }
        }
    }

    Flickable {
        id: scroller
        anchors { left: left.right; right: parent.right; top: parent.top; bottom: footer.top }
        contentHeight: pages.height + 80
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: pages
            x: 48; y: 46; width: scroller.width - 96; spacing: 18

            // ---------- This PC
            Column {
                visible: home.page === "pc"; width: parent.width; spacing: 18
                Heading { text: app.pc.title || "Looking at your laptop" }
                Body { text: app.pc.detail || "Checking the graphics card, memory and microphone." }
                Rectangle {
                    width: parent.width; height: facts.height + 16; radius: 20; color: Theme.panel
                    Column {
                        id: facts
                        y: 8; width: parent.width
                        Repeater {
                            model: app.pc.rows || []
                            Item {
                                id: fact
                                required property var modelData
                                required property int index
                                width: facts.width; height: 50
                                Rectangle { visible: fact.index > 0; x: 22; width: parent.width - 44; height: 1; color: "#14FFFFFF" }
                                Rectangle { x: 22; anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 5
                                            color: fact.modelData.level === "good" ? Theme.good : fact.modelData.level === "ok" ? Theme.gold : Theme.coral }
                                Label { x: 48; anchors.verticalCenter: parent.verticalCenter; text: fact.modelData.name; color: Theme.soft; width: 120 }
                                Label { x: 172; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 194
                                        text: fact.modelData.value; font.weight: Font.DemiBold; maximumLineCount: 2; elide: Text.ElideRight }
                            }
                        }
                    }
                }
                Row {
                    spacing: 10
                    Pill { text: "Set up " + (app.pc.mode === "offline" ? "offline" : "online"); primary: true; enabled: !!app.pc.mode
                           onClicked: { app.useAdvice(); home.page = "brain" } }
                    Pill { text: "Check again"; onClicked: app.checkPc() }
                }
            }

            // ---------- Brain
            Column {
                visible: home.page === "brain"; width: parent.width; spacing: 18
                Heading { text: "Where should it think?" }
                Choice { model: [{value: "offline", label: "Offline"}, {value: "online", label: "Online"}]; value: app.mode
                         onChosen: v => app.setMode(v) }
                Body { text: home.offline ? "Runs entirely on this laptop. Private and free, with simpler skills."
                                          : "Your laptop talks directly to an AI provider, with no server in between. Smarter and faster, but it sends your window contents and a screenshot at every step." }

                Column {
                    visible: home.offline; width: parent.width; spacing: 14
                    Section { visible: home.have; text: "Already on this laptop" }
                    Choice {
                        visible: home.have
                        model: (app.pc.installed || []).map(m => ({value: m, label: m}))
                        value: app.offlineModel; onChosen: v => app.setOfflineModel(v)
                    }
                    Section { text: home.have ? "Or download another" : "Choose a model to download" }
                    Choice { model: app.pc.downloads || []; value: app.offlineModel; onChosen: v => app.setOfflineModel(v) }
                    Body { font.pixelSize: 13; text: home.chosenHere ? "Nothing large to download: only the speech model, about 700 MB, if you don't have it yet."
                                                                     : "Light suits laptops without a graphics card. Standard wants about 6 GB of graphics memory." }
                    Pill { text: home.chosenHere ? "Finish setup" : "Download and install"; primary: !app.busy && !app.canStart
                           enabled: !app.busy; onClicked: app.install() }
                }

                Column {
                    visible: !home.offline; width: parent.width; spacing: 14
                    Section { text: "Provider" }
                    Choice { model: app.providers; value: app.provider; onChosen: v => { key.text = ""; app.setProvider(v) } }
                    Body { font.pixelSize: 13; text: app.providerNote }
                    Section { text: "Your key" }
                    Row {
                        width: parent.width; spacing: 10
                        Rectangle {
                            width: parent.width - getKey.width - 10; height: 42; radius: 14; color: Theme.panel
                            border.width: key.activeFocus ? 2 : 1; border.color: key.activeFocus ? Theme.sky : Theme.line
                            TextInput {
                                id: key
                                anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
                                verticalAlignment: TextInput.AlignVCenter; clip: true
                                echoMode: TextInput.Password; color: Theme.text; font.family: Theme.font; font.pixelSize: 14
                                activeFocusOnTab: true
                                Accessible.name: "API key"
                                onAccepted: app.connectOnline(text)
                                Label { visible: !key.text; anchors.verticalCenter: parent.verticalCenter; color: "#8A96BC"
                                        text: app.hasKey ? "Saved. Paste a new one to replace it" : "Paste it here" }
                            }
                        }
                        Pill { id: getKey; height: 42; text: "Get a key"; onClicked: app.openKeyPage() }
                    }
                    Body { font.pixelSize: 13; text: "Stored in Windows Credential Manager on this laptop." }
                    Pill { text: "Connect"; primary: !app.busy; enabled: !app.busy && (key.text !== "" || app.hasKey)
                           onClicked: { app.connectOnline(key.text); key.text = "" } }
                    Section { visible: app.models.length > 0; text: "Model: " + (app.onlineModel || "choose one") }
                    Rectangle {
                        visible: app.models.length > 0
                        width: parent.width; height: Math.min(200, list.contentHeight + 12); radius: 16; color: Theme.panel
                        ListView {
                            id: list
                            anchors { fill: parent; margins: 6 }
                            clip: true; model: app.models
                            delegate: Rectangle {
                                id: entry
                                required property string modelData
                                width: list.width; height: 34; radius: 10
                                color: modelData === app.onlineModel ? "#30FFFFFF" : pick.containsMouse ? "#16FFFFFF" : "transparent"
                                Label { x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter
                                        text: entry.modelData; font.pixelSize: 13; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                                MouseArea { id: pick; anchors.fill: parent; hoverEnabled: true; onClicked: app.setOnlineModel(entry.modelData) }
                            }
                        }
                    }
                }

                Column {
                    visible: app.setupText !== ""; width: parent.width; spacing: 10
                    Rectangle {
                        visible: app.busy
                        width: parent.width; height: 8; radius: 4; color: "#1CFFFFFF"
                        Rectangle {
                            height: 8; radius: 4; width: Math.max(8, parent.width * app.progress)
                            gradient: Gradient { orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: Theme.coral } GradientStop { position: 1; color: Theme.gold } }
                            Behavior on width { NumberAnimation { duration: 200 } }
                        }
                    }
                    Label { width: parent.width; text: app.setupText; color: app.setupFailed ? Theme.coral : Theme.text }
                }
            }

            // ---------- Voice
            Column {
                visible: home.page === "voice"; width: parent.width; spacing: 20
                Heading { text: "Talk to it" }
                Body { text: "Your voice is turned into text on this laptop, in both modes. No recording is kept." }
                Switcher { width: parent.width; title: "Always listening"
                           detail: "Just talk while Freefall is running. Click the orb to pause."
                           on: app.alwaysListen; onToggled: v => app.setAlwaysListen(v) }
                Switcher { visible: app.alwaysListen; width: parent.width; title: "Only when I say \"computer\""
                           detail: "Useful with other people or a video in the room."
                           on: app.wakeWord; onToggled: v => app.setWakeWord(v) }
                Switcher { width: parent.width; title: "Speak replies"; detail: "Uses the Windows voice."
                           on: app.speakReplies; onToggled: v => app.setSpeak(v) }
                Label { visible: app.busy || app.setupFailed; width: parent.width; text: app.setupText; color: app.setupFailed ? Theme.coral : Theme.soft }
                Section { text: "Language" }
                Body { font.pixelSize: 13; text: "Automatic tells English, German and 23 other European languages apart. For Persian, choose فارسی: it has its own speech model." }
                Choice { model: [{value: "", label: "Automatic"}, {value: "en", label: "English"}, {value: "de", label: "Deutsch"}, {value: "fa", label: "فارسی"}]
                         value: app.language; onChosen: v => app.setLanguage(v) }
                Section { visible: !app.alwaysListen; text: "Key to hold while speaking" }
                Choice { visible: !app.alwaysListen
                         model: [{value: "ctrl_r", label: "Right Ctrl"}, {value: "f8", label: "F8"}, {value: "f9", label: "F9"}]
                         value: app.pttKey; onChosen: v => app.setPttKey(v) }
            }

            // ---------- The bar
            Column {
                visible: home.page === "look"; width: parent.width; spacing: 18
                Heading { text: "Where should the bar be?" }
                Choice { model: [{value: "top", label: "Top"}, {value: "bottom", label: "Bottom"}].concat(app.barPlace === "free" ? [{value: "free", label: "Where I put it"}] : [])
                         value: app.barPlace; onChosen: v => app.setBarPlace(v) }
                Body { text: "Or simply drag the bar to any place, on any screen. It stays there, also after a restart." }
            }

            // ---------- Tips
            Column {
                visible: home.page === "tips"; width: parent.width; spacing: 14
                Heading { text: "What to say" }
                Body { text: "Everything under Instant works without the AI: quick, offline, and the same every time." }
                Repeater {
                    model: [["Instant", ["Open Word", "Switch to Chrome", "Click File", "Show numbers, then say one", "Scroll down",
                                         "Maximize", "Volume up", "Next tab", "Go to youtube.com", "Search PubMed for migraine",
                                         "Remind me in 20 minutes to call Sara", "Open Chrome and maximize"]],
                            ["Dictation", ["Start dictation", "New paragraph", "Scratch that", "Stop dictation"]],
                            ["With text selected", ["Translate this to Persian", "Explain this", "Summarize this", "Correct this", "Insert it"]],
                            ["Chess", ["Knight to f3", "e2 to e4", "Castle kingside", "Make a move (against the computer)"]],
                            ["Freefall itself", ["Stop listening", "Report a problem", "Quit Freefall"]],
                            ["Your own shortcuts", ["When I say work mode, open Word and open EndNote", "Show my shortcuts", "Forget the shortcut work mode"]],
                            ["Anything else", ["Open Notepad and write a shopping list", "Where do I change the font?", "Stop"]]]
                    Rectangle {
                        id: tip
                        required property var modelData
                        width: parent.width; height: tipText.height + 30; radius: 18; color: Theme.panel
                        Column {
                            id: tipText
                            x: 20; y: 15; width: parent.width - 40; spacing: 10
                            Label { width: parent.width; text: tip.modelData[0]; font.pixelSize: 16; font.weight: Font.DemiBold }
                            Flow {
                                width: parent.width; spacing: 8
                                Repeater {
                                    model: tip.modelData[1]
                                    Rectangle {
                                        id: phrase
                                        required property string modelData
                                        width: words.implicitWidth + 24; height: 30; radius: 15; color: "#14FFFFFF"
                                        Label { id: words; anchors.centerIn: parent; text: phrase.modelData; font.pixelSize: 13; wrapMode: Text.NoWrap }
                                    }
                                }
                            }
                        }
                    }
                }
                Body { topPadding: 6; text: "It asks before it sends, deletes, buys or installs. It can still make mistakes, so watch it work, and keep it away from banking." }
            }
        }
    }

    Item {
        id: footer
        anchors { left: left.right; right: parent.right; bottom: parent.bottom }
        height: 76
        Rectangle { width: parent.width; height: 1; color: "#14FFFFFF" }
        Label { x: 48; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 350; color: Theme.soft; font.pixelSize: 13
                text: app.canStart ? "Ready when you are." : home.offline ? "Finish the offline setup to begin." : "Connect a provider to begin." }
        Pill { visible: app.started; anchors { right: start.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
               text: "Quit Freefall"; onClicked: app.quitApp() }
        Pill { anchors { right: parent.right; rightMargin: 48; verticalCenter: parent.verticalCenter }
               id: start; text: app.started ? "Done" : "Start"; primary: app.canStart; enabled: app.canStart; onClicked: app.startAssistant() }
    }
}
