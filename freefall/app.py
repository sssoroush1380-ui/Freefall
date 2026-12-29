"""The Freefall app: a floating bar, a click-through overlay and a settings window."""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import Property, QObject, QPoint, QStandardPaths, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCursor, QDesktopServices, QFontDatabase, QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import doctor
from .llm import Model, ModelError
from .settings import PROVIDERS, Settings, get_key, set_key

UI = Path(__file__).parent / "ui"
WINDOWS = sys.platform == "win32"
LIVE, TAP = "I'm listening. Just tell me what to do", "Click the orb and speak, or click here to type"
DICTATING = 'Dictating. Say "stop dictation" to finish'
PAUSED = "Paused. Click the orb and I'll listen again"


def prop(name: str, kind, signal: str = "changed"):
    """A read-only QML property backed by self._name."""
    return Property(kind, lambda self: getattr(self, "_" + name), notify=globals()[signal])


changed = Signal()
levelChanged = Signal()


class App(QObject):
    changed = changed
    levelChanged = levelChanged
    acted = Signal()
    event = Signal(str, dict)   # from worker threads; delivered on the UI thread
    closeHome = Signal()
    showHome = Signal()
    quitNow = Signal()

    def __init__(self, settings: Settings, engine=None):
        super().__init__()
        self.settings, self.engine = settings, engine
        self._state, self._caption, self._level = "idle", "", 0.0
        self._target, self._actionText, self._actionType = None, "", ""
        self._numbers: list[dict] = []
        self._dictating = self._answering = False
        self._yesNo = self._busy = self._setupFailed = self._started = self._canStart = self._hasKey = False
        self._muted = False
        self._caption = self._hint()
        self._setupText, self._progress = "", 0.0
        self._pc: dict = {}
        self._models: list[str] = []
        self._previous_window = 0
        self._screen = None
        self.overlay = None
        self.windows: list = []
        families = QFontDatabase.families()
        self._fontFamily = next((f for f in ("Segoe UI Variable Display", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans")
                                 if f in families), QGuiApplication.font().family())
        self._reducedMotion = _reduced_motion()
        self.event.connect(self._on_event, Qt.ConnectionType.QueuedConnection)
        self._calm = QTimer(self, singleShot=True, interval=7000)
        self._calm.timeout.connect(self._rest)
        self._on_ready = None  # called once, when it is first known whether setup is complete

    state, caption = prop("state", str), prop("caption", str)
    level = prop("level", float, "levelChanged")
    target, actionText, actionType = prop("target", "QVariant"), prop("actionText", str), prop("actionType", str)
    numbers, answering, dictating = prop("numbers", "QVariantList"), prop("answering", bool), prop("dictating", bool)
    yesNo, busy, started = prop("yesNo", bool), prop("busy", bool), prop("started", bool)
    canStart, hasKey, setupFailed = prop("canStart", bool), prop("hasKey", bool), prop("setupFailed", bool)
    setupText, progress = prop("setupText", str), prop("progress", float)
    pc, models = prop("pc", "QVariantMap"), prop("models", "QStringList")
    muted = prop("muted", bool)
    fontFamily, reducedMotion = prop("fontFamily", str), prop("reducedMotion", bool)
    resting = Property(bool, lambda s: s._caption in (LIVE, TAP, PAUSED, DICTATING), notify=changed)
    mode = Property(str, lambda s: s.settings.mode, notify=changed)
    provider = Property(str, lambda s: s.settings.provider, notify=changed)
    offlineModel = Property(str, lambda s: s.settings.offline_model, notify=changed)
    onlineModel = Property(str, lambda s: s.settings.online_model, notify=changed)
    pttKey = Property(str, lambda s: s.settings.ptt_key, notify=changed)
    language = Property(str, lambda s: s.settings.language, notify=changed)
    alwaysListen = Property(bool, lambda s: s.settings.always_listen, notify=changed)
    wakeWord = Property(bool, lambda s: s.settings.wake_word, notify=changed)
    barPlace = Property(str, lambda s: s.settings.bar, notify=changed)
    speakReplies = Property(bool, lambda s: s.settings.speak, notify=changed)
    providers = Property("QVariantList", lambda s: [{"value": k, "label": p["name"]} for k, p in PROVIDERS.items()],
                         constant=True)
    providerNote = Property(str, lambda s: PROVIDERS[s.settings.provider]["note"], notify=changed)

    def emit_event(self, kind: str, **data) -> None:
        self.event.emit(kind, data)

    # --- what the engine reports ---

    @Slot(str, dict)
    def _on_event(self, kind: str, d: dict) -> None:
        if kind == "level":
            self._level = d["value"]
            self.levelChanged.emit()
            return
        if kind == "quit":
            QTimer.singleShot(900, self.quitApp)  # long enough to read the goodbye
            return
        if kind == "sleep":
            self.engine.sleep()
            return
        if kind == "report":
            self.report()
            return
        if kind == "answer":  # grows while it is being written
            self._state, self._caption, self._answering = "thinking", d["text"], True
            self.changed.emit()
            return
        if kind == "numbers":
            self._numbers = [self._local(r, d["screen"]) for r in d["items"]]
            self.changed.emit()
            return
        if kind == "readiness":
            self._hasKey, self._canStart = d["key"], d["start"]
            self.changed.emit()
            if self._on_ready:
                self._on_ready, act = None, self._on_ready
                act()
            return
        if kind not in ("pc", "setup"):
            self._calm.stop()
        if kind == "mic":
            self._muted = d["state"] == "muted"
            if self._state in ("thinking", "acting", "asking"):
                return  # speaking while it works: keep showing the work
            self._state, self._caption = {
                "listening": ("listening", "Listening"), "heard": ("listening", "Got it"),
                "silence": ("idle", self._hint()),
                "muted": ("idle", PAUSED)}[d["state"]]
        elif kind == "loading":
            self._state, self._caption = "loading", d["text"]
        elif kind == "ready":
            self._rest()
            return
        elif kind == "notice":
            self._state, self._caption = "idle", d["text"]
            self._calm.start(15_000)
        elif kind == "started":
            self._state, self._caption = "thinking", d["text"]
            self._target, self._answering = None, False
        elif kind == "thinking":
            self._state = "thinking"
        elif kind == "acting":
            self._state, self._actionText, self._actionType = "acting", d["text"], d["type"]
            self._caption = d["text"] or self._caption
            self._aim(d)
            self.acted.emit()
        elif kind == "asking":
            self._state, self._caption = "asking", d["text"]
            self._yesNo = d["text"].startswith(("Should I ", "Are you "))
        elif kind == "finished":
            self._state, self._caption, self._target = "idle", d["text"] or self._hint(), None
            self._dictating, self._answering = d.get("dictating", False), d.get("answer", False)
            if not self._numbers:  # an answer stays until the next command, or two minutes
                self._calm.start(120_000 if self._answering else 7000)
        elif kind == "pc":
            self._pc = d
            if d["installed"] and self.settings.offline_model not in d["installed"]:
                self.settings.offline_model = d["model"]
                self._refresh_ready()
        elif kind == "setup":
            self._busy, self._setupFailed = d.get("busy", True), d.get("failed", False)
            self._setupText, self._progress = d["text"], d.get("progress", 0.0)
            self._models = d.get("models", self._models)
            if not self._busy:
                self._refresh_ready()
        self.changed.emit()

    def _hint(self) -> str:
        return PAUSED if self._muted else DICTATING if self._dictating else LIVE if self.settings.always_listen else TAP

    def _rest(self) -> None:
        self._answering = False
        self._state, self._caption = "idle", self._hint()
        self.changed.emit()

    def _aim(self, d: dict) -> None:
        """Physical screen pixels to overlay coordinates."""
        if d["point"] is None:
            return
        target = self._local(d["rect"] or (*d["point"], *d["point"]), d["screen"])
        centre = self._local((*d["point"], *d["point"]), d["screen"])
        self._target = target | {"cx": centre["x"], "cy": centre["y"]}

    def _local(self, r, physical) -> dict:
        left, top, *_ = physical
        screen = next((s for s in QGuiApplication.screens() if s.geometry().topLeft() == QPoint(left, top)),
                      QGuiApplication.primaryScreen())
        if self.overlay and self._screen is not screen:
            self._screen = screen
            cover(self.overlay, screen)
        k = screen.devicePixelRatio()
        return {"x": (r[0] - left) / k, "y": (r[1] - top) / k, "w": (r[2] - r[0]) / k, "h": (r[3] - r[1]) / k}

    # --- what the user does ---

    @Slot(str)
    def submit(self, text: str) -> None:
        if text.strip() and self.engine:
            self.engine.submit(text)

    @Slot(bool)
    def answer(self, yes: bool) -> None:
        self.submit("yes" if yes else "no")

    @Slot()
    def stop(self) -> None:
        if self.engine:
            self.engine.stop()

    @Slot()
    def tap(self) -> None:
        if self.engine:
            self.engine.tap()

    @Slot()
    def rememberWindow(self) -> None:
        if WINDOWS:
            self._previous_window = ctypes.windll.user32.GetForegroundWindow()

    @Slot()
    def restoreWindow(self) -> None:
        """Give focus back to the app the user was in, because that is the one to work on."""
        if WINDOWS and self._previous_window:
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(self._previous_window))

    # --- where the bar is ---

    @Slot(result="QPoint")
    def pointer(self) -> QPoint:
        return QCursor.pos()

    @Slot(int, result="QVariantMap")
    def barAnchor(self, half_width: int) -> dict:
        """The middle of the bar, the edge it hangs from, and whether it grows downwards."""
        s = self.settings
        screen = QGuiApplication.primaryScreen()
        if s.bar == "free":
            screen = QGuiApplication.screenAt(QPoint(s.bar_x, s.bar_y)) or screen  # that monitor may be gone
        area = screen.availableGeometry()
        if s.bar != "free":
            return {"x": area.center().x(), "y": area.top() - 4 if s.bar == "top" else area.bottom() - 6, "down": s.bar == "top"}
        x = min(max(s.bar_x, area.left() + half_width), area.right() - half_width)
        y = min(max(s.bar_y, area.top() - 10), area.bottom() + 10)
        return {"x": x, "y": y, "down": y < area.center().y()}

    @Slot(int, int, int)
    def barMoved(self, middle: int, top: int, bottom: int) -> None:
        screen = QGuiApplication.screenAt(QPoint(middle, (top + bottom) // 2)) or QGuiApplication.primaryScreen()
        upper = (top + bottom) // 2 < screen.availableGeometry().center().y()
        self.settings.bar, self.settings.bar_x, self.settings.bar_y = "free", middle, top if upper else bottom
        self.settings.save()
        self.changed.emit()

    @Slot(str)
    def setBarPlace(self, place: str) -> None:
        self.settings.bar = place
        self.settings.save()
        self.changed.emit()

    @Slot()
    def quitApp(self) -> None:
        for w in self.windows:
            w.hide()  # gone at once; the rest is tidying up
        if self.engine:
            self._background(lambda: (self.engine.shut_down(), self.quitNow.emit()))
        else:
            self.quitNow.emit()

    @Slot()
    def report(self) -> None:
        def work():
            try:
                self.emit_event("notice", text=f"Saved on your desktop: {write_report(self).name}. It contains a picture of your screen.")
            except Exception as e:
                self.emit_event("notice", text=f"I couldn't save the report: {e}")
        self._background(work)

    @Slot()
    def openHome(self) -> None:
        self.showHome.emit()

    @Slot()
    def startAssistant(self) -> None:
        self.settings.ready = True
        self._save()
        self.closeHome.emit()
        if not self._started:
            self._started = True
            self.engine.start()
        self.changed.emit()

    # --- settings ---

    def _save(self, reload: bool = False, voice: bool = True) -> None:
        self.settings.save()
        self._refresh_ready()
        if reload and self._started:
            self.engine.reload(voice)
        self.changed.emit()

    def _refresh_ready(self) -> None:
        """Off the UI thread: Windows takes seconds to report that Ollama isn't running."""
        def work():
            s = self.settings
            if s.mode == "online":
                key = bool(get_key(s.provider))
                self.emit_event("readiness", key=key, start=key and bool(s.online_model) and speech_ready(s))
            else:
                self.emit_event("readiness", key=False, start=s.offline_model in doctor.installed_models() and speech_ready(s))
        self._background(work)

    @Slot(str)
    def setMode(self, mode: str) -> None:
        self.settings.mode, self._setupText = mode, ""
        if self._started:
            self._on_ready = lambda: None if self._canStart else self.openHome()
        self._save(reload=True, voice=False)

    @Slot(str)
    def setOfflineModel(self, name: str) -> None:
        self.settings.offline_model = name
        self._save(reload=True, voice=False)

    @Slot(str)
    def setProvider(self, name: str) -> None:
        self.settings.provider, self.settings.online_model = name, PROVIDERS[name]["model"]
        self._models, self._setupText = [], ""
        self._save()

    @Slot(str)
    def setOnlineModel(self, name: str) -> None:
        self.settings.online_model = name
        self._save()

    @Slot(str)
    def setPttKey(self, key: str) -> None:
        self.settings.ptt_key = key
        self._save(reload=True)

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        def work():
            try:
                if not speech_ready(self.settings):
                    self._speech()
                    self._setup("", busy=False)
                if self._started:
                    self.engine.reload()
            except Exception as e:
                self._setup(f"The speech model didn't download: {e}", busy=False, failed=True)
        self.settings.language = language
        self._save()
        self._background(work)

    @Slot(bool)
    def setWakeWord(self, on: bool) -> None:
        self.settings.wake_word = on
        self._save(reload=True)

    @Slot(bool)
    def setAlwaysListen(self, on: bool) -> None:
        self.settings.always_listen, self._muted = on, False
        self._save(reload=True)

    @Slot(bool)
    def setSpeak(self, on: bool) -> None:
        self.settings.speak = on
        self._save(reload=True)

    @Slot()
    def copyAnswer(self) -> None:
        QGuiApplication.clipboard().setText(self._caption)

    @Slot()
    def openKeyPage(self) -> None:
        QDesktopServices.openUrl(QUrl(PROVIDERS[self.settings.provider]["keys"]))

    # --- checks and downloads ---

    @Slot()
    def checkPc(self) -> None:
        self._background(lambda: self.emit_event("pc", **describe(doctor.inspect())))

    @Slot()
    def useAdvice(self) -> None:
        self.settings.mode, self.settings.offline_model = self._pc["mode"], self._pc["model"]
        self._save()

    @staticmethod
    def _background(work) -> None:
        threading.Thread(target=work, daemon=True).start()

    def _setup(self, text: str, **more) -> None:
        self.emit_event("setup", text=text, **more)

    def _speech(self) -> None:
        from .voice import Transcriber
        if speech_ready(self.settings):
            return  # it is already here, and updates don't change that
        self._setup("Getting the speech model ready, up to 700 MB. It is only downloaded once.", progress=0.05)
        Transcriber(self.settings.config().voice, download=True)

    @Slot()
    def install(self) -> None:
        def work():
            try:
                if doctor.ollama_state() == "missing":
                    self._setup("Installing Ollama, which runs the model. Windows may ask for permission.")
                    doctor.install_ollama()
                if doctor.ollama_state() != "running":
                    self._setup("Starting Ollama")
                    doctor.start_ollama()
                    for _ in range(30):
                        if doctor.ollama_state() == "running":
                            break
                        threading.Event().wait(1)
                self._speech()
                name = self.settings.offline_model
                if name not in doctor.installed_models():
                    doctor.pull(name, lambda p: self._setup(f"Downloading the model, {p:.0%}", progress=p))
                    self.emit_event("pc", **describe(doctor.inspect()))
                self._setup("All set. This works without internet now.", busy=False)
            except FileNotFoundError:
                self._setup("Windows couldn't install Ollama by itself. Get it from ollama.com/download, then try again.",
                            busy=False, failed=True)
            except Exception as e:
                self._setup(f"That didn't finish: {e}", busy=False, failed=True)
        self._setup("Starting")
        self._background(work)

    @Slot(str)
    def connectOnline(self, key: str) -> None:
        def work():
            provider = self.settings.provider
            try:
                self._setup("Checking your key", progress=0.4)
                models = Model(self.settings.config(), key.strip() or get_key(provider)).list_models()
                if key.strip():
                    set_key(provider, key)
                self._speech()
                chosen = self.settings.online_model
                text = "Connected." if chosen else "Connected. Now choose a model that can see images."
                self._setup(text, busy=False, models=models)
            except ModelError as e:
                refused = any(code in str(e) for code in ("answered 400", "answered 401", "answered 403"))
                self._setup("The provider didn't accept this key. Check that you copied all of it." if refused else str(e),
                            busy=False, failed=True)
            except Exception as e:
                self._setup(f"That didn't finish: {e}", busy=False, failed=True)
        self._background(work)


def describe(pc: doctor.PC) -> dict:
    advice = doctor.advise(pc)
    graded = lambda v, good, ok: "good" if v >= good else "ok" if v >= ok else "bad"
    memory = f", {pc.vram:.0f} GB of its own memory" if pc.vram >= 1 else ", shares the main memory"
    ollama = {"running": "Ollama is here, no model yet", "installed": "Ollama is here, no model yet", "missing": "None yet, only needed offline"}
    rows = [
        ("Windows", pc.system, "good"),
        ("Processor", f"{pc.cpu or 'Unknown'}, {pc.cores} threads", graded(pc.cores, 8, 4)),
        ("Memory", f"{pc.ram:.0f} GB", graded(pc.ram, 15, 7.5)),
        ("Graphics", (pc.gpu + memory) if pc.gpu else "None found", graded(pc.vram, 5.5, 3.5)),
        ("Free space", f"{pc.disk:.0f} GB", graded(pc.disk, 15, 8)),
        ("Microphone", pc.microphone or "None found", "good" if pc.microphone else "bad"),
        ("Offline model", doctor.best_installed(pc.models) or ollama[pc.ollama],
         "good" if doctor.best_installed(pc.models) else "ok"),
    ]
    models = [m for m in pc.models if m.startswith(doctor.VISION)]
    downloads = [{"value": n, "label": f"{label}, {doctor.SIZES[n]} GB"} for n, label in
                 (("qwen3-vl:2b-instruct", "Light"), ("qwen3-vl:4b-instruct", "Standard"), ("qwen3-vl:8b-instruct", "Large"))
                 if n not in models and (n != "qwen3-vl:8b-instruct" or pc.vram >= 10)]
    return {"installed": models, "downloads": downloads, "title": advice.title, "detail": advice.detail, "mode": advice.mode, "model": advice.model,
            "rows": [{"name": n, "value": v, "level": g} for n, v, g in rows]}


def speech_ready(s: Settings) -> bool:
    from .voice import downloaded
    return downloaded(s.config().voice.whisper)


def write_report(app: "App") -> Path:
    """Everything needed to find a fault, in one file on the desktop. Only made when the user asks for it."""
    import time
    import zipfile
    from .settings import folder
    path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)) / \
        time.strftime("Freefall-report-%Y%m%d-%H%M%S.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("log.txt", "log-previous.txt", "settings.json"):  # the settings never contain the key
            if (folder() / name).exists():
                z.write(folder() / name, name)
        z.writestr("pc.txt", str(doctor.inspect()))
        if app.engine:
            z.writestr("last-commands.txt", "\n".join(app.engine.shared.recent))
        if WINDOWS:
            import mss
            import mss.tools
            with mss.mss() as shot:
                for i, monitor in enumerate(shot.monitors[1:], 1):
                    im = shot.grab(monitor)
                    z.writestr(f"screen-{i}.png", mss.tools.to_png(im.rgb, im.size))
    return path


def _reduced_motion() -> bool:
    if not WINDOWS:
        return False
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # "animation effects" setting
    return not on.value


def cover(window, screen) -> None:
    g = screen.geometry()
    window.setScreen(screen)
    # One pixel short: Windows treats exact full-screen windows specially and may drop transparency.
    window.setGeometry(g.x(), g.y(), g.width(), g.height() - 1)


def add_tray(app: App) -> QSystemTrayIcon:
    """The icon next to the clock: always there, always with a way out."""
    menu = QMenu()
    menu.addAction("Settings", app.openHome)
    menu.addAction("Pause or resume listening", app.tap)
    menu.addAction("Report a problem", app.report)
    menu.addSeparator()
    menu.addAction("Quit Freefall", app.quitApp)
    tray = QSystemTrayIcon(QIcon(str(UI / "icon.ico")))
    tray.setToolTip("Freefall")
    tray.setContextMenu(menu)
    tray.menu = menu  # keep it alive
    tray.activated.connect(lambda why: app.openHome() if why == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()
    return tray


def hide_from_capture(window) -> None:
    """The model must see the apps, not our own drawings."""
    if WINDOWS and not os.environ.get("FREEFALL_CAPTURABLE"):
        ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(window.winId())), 0x11)


def build(app: App) -> tuple[QQmlApplicationEngine, dict]:
    qml = QQmlApplicationEngine()
    qml.rootContext().setContextProperty("app", app)
    windows = {}
    for name in ("Overlay", "Bar", "Home"):
        qml.load(QUrl.fromLocalFile(str(UI / f"{name}.qml")))
    for w in qml.rootObjects():
        windows[w.objectName()] = w
    if len(windows) != 3:
        raise RuntimeError("the interface files could not be loaded")
    app.overlay, app.windows = windows["overlay"], list(windows.values())
    cover(windows["overlay"], QGuiApplication.primaryScreen())
    app.showHome.connect(lambda: (windows["home"].show(), windows["home"].raise_(), windows["home"].requestActivate()))
    app.closeHome.connect(lambda: (windows["home"].hide(), windows["overlay"].show(), windows["bar"].show()))
    return qml, windows


def selftest() -> int:
    """Proves that a packaged build contains everything it needs."""
    import keyring
    import sounddevice  # noqa: F401
    from .voice import Speaker, Transcriber
    from .windows import WindowsDesktop
    print(doctor.inspect())
    desktop = WindowsDesktop()
    print(desktop.observe().describe())
    assert len(desktop._start_menu()) > 5
    assert len(desktop.screenshot((0, 0, 400, 300))) > 500
    set_key("selftest", "x")
    assert get_key("selftest") == "x"
    keyring.delete_password("Freefall", "selftest")
    Speaker()
    Transcriber(Settings().config().voice, download=True)
    from . import chess
    chess.Memory()
    import chess as rules
    assert chess.best_move(rules.Board(), 0.2)
    from . import tinyasr
    import numpy as np
    for language in ("en", "fa"):
        assert tinyasr.available(language)
        tinyasr.TinyEars(language).transcribe(np.zeros(16000, np.float32))
    from .planner import Planner
    import time
    planner = Planner()
    start = time.perf_counter()
    steps, sure = planner.plan("chrome.exe", "News", "could you get me some jazz on youtube")
    print(f"small planner: {steps}, {sure:.0%} sure, {time.perf_counter() - start:.2f}s")
    assert steps == ["search youtube: jazz"] or "jazz" in steps[-1]
    print("SELFTEST OK")
    return 0


def main() -> int:
    if not WINDOWS:
        print("Freefall controls Windows, so it only runs there.")
        return 1
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "FreefallApp")  # held until we exit
    if ctypes.get_last_error() == 183:
        return 0  # already running
    from .engine import Engine
    from .windows import WindowsDesktop
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Freefall")  # our icon in the taskbar, not Python's
    QQuickWindow.setDefaultAlphaBuffer(True)
    gui = QApplication(sys.argv)
    gui.setApplicationName("Freefall")
    gui.setWindowIcon(QIcon(str(UI / "icon.ico")))
    settings = Settings.load()
    app = App(settings)
    app.engine = Engine(settings, app.emit_event, WindowsDesktop)
    qml, windows = build(app)
    gui.setQuitOnLastWindowClosed(False)
    app.quitNow.connect(gui.quit)
    tray = add_tray(app)  # noqa: F841 (it lives as long as this name does)
    windows["home"].closing.connect(lambda *_: None if app._started else app.quitApp())
    for name in ("overlay", "bar"):
        hide_from_capture(windows[name])
    app.engine.own_windows = [int(windows["bar"].winId())]
    # The installer sets this event when it needs our files to be free.
    kernel32.CreateEventW.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    leave = kernel32.CreateEventW(None, True, False, "FreefallQuit")
    app._background(lambda: (kernel32.WaitForSingleObject(leave, 0xFFFFFFFF), app.emit_event("quit")))
    app.checkPc()
    if "--selftest" in sys.argv:
        try:
            code = selftest()
        except BaseException:
            traceback.print_exc()
            code = 1
        sys.stdout.flush()
        os._exit(code)
    app._on_ready = lambda: app.startAssistant() if settings.ready and app._canStart else windows["home"].show()
    app._refresh_ready()
    code = gui.exec()
    sys.stdout.flush()
    os._exit(code)  # don't wait for the voice and agent threads


if __name__ == "__main__":
    raise SystemExit(main())
