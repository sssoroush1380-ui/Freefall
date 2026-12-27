"""The interface on a real Windows desktop: focus, click-through, capture. python tests/windows_ui.py OUT_DIR"""
import base64
import ctypes
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

os.environ["FREEFALL_CAPTURABLE"] = "1"
os.environ["APPDATA"] = tempfile.mkdtemp()

import mss
from PIL import Image
from PySide6.QtCore import Q_ARG, QMetaObject, Qt
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication
from windows_smoke import document_text, is_notepad, wait_for

from freefall import app as ui
from freefall.engine import Engine
from freefall.settings import Settings
from freefall.windows import WindowsDesktop

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
user32 = ctypes.windll.user32
turns, failed = [], []


class FakeModel:
    def stream(self, system, user, image, cancel, schema=None):
        if user.startswith("PLAN"):
            yield '{"steps": [{"do": "screen", "what": "the test"}]}'
            return
        time.sleep(1.2)
        yield json.dumps({"thought": "", "actions": turns.pop(0)})


QQuickWindow.setDefaultAlphaBuffer(True)
gui = QApplication(sys.argv)
gui.setQuitOnLastWindowClosed(False)
settings = Settings()
assert settings.bar == "top"
app = ui.App(settings)
app.engine = Engine(settings, app.emit_event, WindowsDesktop, FakeModel)
app.engine.reload = lambda voice=True: None
settings.speak = False
qml, win = ui.build(app)
bar = win["bar"]
app.engine.own_windows = [int(bar.winId())]


def on_ui(obj, method):
    QMetaObject.invokeMethod(obj, method, Qt.ConnectionType.BlockingQueuedConnection)


def shot(name):
    with mss.mss() as s:
        im = s.grab(s.monitors[1])
        image = Image.frombytes("RGB", im.size, im.rgb)
        image.save(out / f"{name}.png")
        small = io.BytesIO()
        image.save(small, "JPEG", quality=72)
        print(f"IMAGE {name} {base64.b64encode(small.getvalue()).decode()}")


def finish(*turn_list):
    turns[:] = turn_list
    app.engine.submit("carry out the test")
    wait_for(lambda: not turns and not app.engine.session.expecting, 30)


def test():
    d = WindowsDesktop()
    on_ui(app, "checkPc")
    on_ui(win["home"], "show")
    wait_for(lambda: app._pc)
    time.sleep(1.5)
    shot("windows-home")
    print("this PC:", app._pc)

    d.open_app("notepad")
    wait_for(lambda: is_notepad(d))
    notepad = d.context().window
    user32.MoveWindow(ctypes.c_void_p(notepad), 40, 20, 940, 740, True)
    on_ui(app, "startAssistant")
    time.sleep(1.5)
    assert d.context().window == notepad, "showing the bar stole the focus"

    # At the top by default; dragging moves it, and it remembers the place.
    l, t, r, b = d.observe().screen
    dpr = bar.devicePixelRatio()
    shot("windows-top")
    assert abs(bar.y()) < 40 and abs(bar.x() + bar.width() / 2 - (r - l) / dpr / 2) < 4, (bar.x(), bar.y())
    grip = lambda: (int((bar.x() + 320) * dpr), int((bar.y() + 26) * dpr))
    x, y = grip()
    d.drag(x, y, x - 90, y + 300)
    time.sleep(0.6)
    print("dragged to", bar.x(), bar.y(), settings.bar, settings.bar_x, settings.bar_y)
    assert settings.bar == "free" and Settings.load().bar == "free" and bar.y() > 200 and not bar.property("typing")
    QMetaObject.invokeMethod(app, "setBarPlace", Qt.ConnectionType.BlockingQueuedConnection, Q_ARG(str, "bottom"))
    time.sleep(0.6)
    assert settings.bar == "bottom" and bar.y() > 500, bar.y()

    done = [{"type": "done", "text": "I wrote it in Notepad."}]
    threading.Timer(2.0, lambda: shot("windows-working")).start()
    finish([{"type": "click", "id": 1}, {"type": "type", "text": "from the agent"}], [{"type": "wait"}], done)
    assert document_text(d) == "from the agent", ascii(document_text(d))
    time.sleep(0.5)
    shot("windows-done")

    # A click aimed at something underneath the bar must reach it, not the bar.
    l, t, r, b = d.observe().screen
    dpr = bar.devicePixelRatio()
    x, y = int((bar.x() + bar.width() / 2) * dpr), int((bar.y() + bar.height() / 2) * dpr)
    finish([{"type": "click", "x": round((x - l) * 1000 / (r - l)), "y": round((y - t) * 1000 / (b - t)), "target": "page"},
            {"type": "type", "text": "!"}], done)
    assert not bar.property("typing") and document_text(d) == "from the agent!", ascii(document_text(d))

    # A person's click on the bar opens typing, and afterwards their app gets the focus back.
    d.own_windows = []
    d.click(int((bar.x() + 200) * dpr), y)
    wait_for(lambda: bar.property("typing"), 5)
    wait_for(lambda: d.context().window == int(bar.winId()), 5)
    turns[:] = [done]
    d.type_text("write more")
    time.sleep(0.4)
    shot("windows-typing")
    d.press(["enter"])
    wait_for(lambda: not turns, 10)
    wait_for(lambda: d.context().window == notepad, 5)
    assert document_text(d) == "from the agent!"

    # The model must not see our own windows.
    time.sleep(8)
    region = tuple(int(v * dpr) for v in (bar.x() + 40, bar.y() + 30, bar.x() + 300, bar.y() + 60))
    seen = d._mss.grab(region).rgb
    for name in ("bar", "overlay"):
        assert user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(win[name].winId())), 0x11), "affinity refused"
    time.sleep(0.5)
    hidden = d._mss.grab(region).rgb
    dark = lambda px: sum(px) / len(px)
    print("bar brightness when capturable / hidden:", round(dark(seen)), round(dark(hidden)))
    assert dark(hidden) > dark(seen) + 60
    # A way out that works: the cross on the bar.
    os.environ.pop("FREEFALL_CAPTURABLE")
    from freefall.app import write_report
    print("report:", write_report(app))
    left = threading.Event()
    app.quitNow.connect(left.set, Qt.ConnectionType.DirectConnection)
    d.own_windows = []
    d.click(int((bar.x() + bar.width() - 18 - 16 - 15) * dpr), int((bar.y() + bar.height() / 2) * dpr))
    assert left.wait(6), "the exit button did nothing"
    assert not bar.isVisible()
    print("ALL OK")


def guarded():
    try:
        test()
    except BaseException:
        failed.append(1)
        traceback.print_exc()
        shot("windows-failure")
    finally:
        QMetaObject.invokeMethod(gui, "quit", Qt.ConnectionType.QueuedConnection)


threading.Thread(target=guarded, daemon=True).start()
gui.exec()
sys.stdout.flush()
os._exit(bool(failed))
