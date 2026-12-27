"""Renders every screen to PNG files so the design can be looked at: python tests/render_ui.py OUT_DIR"""
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from freefall import app as ui
from freefall.doctor import PC
from freefall.settings import Settings

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
QQuickWindow.setDefaultAlphaBuffer(True)
gui = QApplication(sys.argv)
app = ui.App(Settings())
app._refresh_ready = lambda: None
qml, win = ui.build(app)
example = ui.describe(PC("Windows 11 (build 26100)", "Example processor", 12, 16, "Integrated graphics", 0.5, 120,
                         "Microphone Array", "installed", ("gemma4:e4b", "offline-assistant:latest")))
action = dict(type="click", text="Clicking Save", screen=(0, 0, 1920, 1080), point=(500, 300), rect=(450, 280, 550, 320))
E = app.emit_event


def state(name, value):
    app._state = name
    app._caption = value
    app.changed.emit()


def page(name, mode="offline"):
    app.settings.mode = mode
    app.changed.emit()
    win["home"].setProperty("page", name)


shots = [
    ("home-pc", "home", lambda: E("pc", **example)),
    ("home-offline", "home", lambda: (page("brain"), E("setup", text="Downloading the model, 42%", progress=0.42))),
    ("home-online", "home", lambda: (page("brain", "online"), E("setup", text="Connected.", busy=False, models=["model-a", "model-b", "model-c"]))),
    ("home-voice", "home", lambda: page("voice")),
    ("home-tips", "home", lambda: page("tips")),
    ("bar-idle", "bar", lambda: state("idle", ui.LIVE)),
    ("bar-listening", "bar", lambda: (state("listening", "Listening"), E("level", value=0.8))),
    ("bar-working", "bar", lambda: E("acting", **action)),
    ("overlay", "overlay", lambda: None),
    ("overlay-numbers", "overlay", lambda: E("numbers", screen=(0, 0, 1920, 1080), items=[(100 + 170 * (i % 9), 120 + 90 * (i // 9), 220 + 170 * (i % 9), 160 + 90 * (i // 9)) for i in range(27)])),
    ("bar-answer", "bar", lambda: (E("numbers", screen=None, items=[]), E("finished", answer=True, text="مطالعه نشان داد که این دارو خطر سکته را کاهش می‌دهد، اما عوارض گوارشی در گروه درمان شایع‌تر بود.\n\nThe study found that the drug lowered the risk of stroke, but stomach side effects were more common."))),
    ("bar-dictating", "bar", lambda: E("finished", dictating=True, text="The first sentence.")),
    ("bar-asking", "bar", lambda: E("asking", text='Should I click "Send"?')),
    ("bar-done", "bar", lambda: E("finished", text="Your shopping list is in Notepad with milk, eggs and bread, one item per line. I haven't saved it.")),
]
for w in win.values():
    w.show()


def step(i=0):
    if i == len(shots):
        gui.quit()
        return
    name, window, prepare = shots[i]
    prepare()

    def grab():
        win[window].grabWindow().save(str(out / f"{name}.png"))
        step(i + 1)
    QTimer.singleShot(1100, grab)


step()
gui.exec()
print("rendered", len(shots))

