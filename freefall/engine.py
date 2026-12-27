"""Everything behind the interface, free of any UI toolkit: threads, voice, agent. Reports through emit()."""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

from . import chess
from .agent import SYSTEM, Agent
from .llm import Model, ModelError
from .session import Session
from .instant import Shared
from .planner import Planner
from .settings import Settings, folder, get_key


CHESS_WORDS = "Knight to f3. e2 to e4. Bishop takes c6. Queen to d5. Castle kingside. Pawn to a4."


class Engine:
    def __init__(self, settings: Settings, emit: Callable[..., None], make_desktop: Callable, make_model=None):
        self.settings, self.emit = settings, emit
        self._make_desktop = make_desktop
        self._make_model = make_model or self._shared_model
        self._model: tuple | None = None
        self.memory = chess.Memory(folder() / "chess-pieces.npz")
        self.shared = Shared(folder() / "shortcuts.json")
        self._desktop = None
        self.planner = None
        self.session = Session()
        self.own_windows: list[int] = []
        self.listener = self.speaker = self.takeover = None
        self._voice_lock = threading.Lock()
        self._warm = ""

    def start(self) -> None:
        threading.Thread(target=self._agent_loop, daemon=True, name="agent").start()
        self.reload()

    def reload(self, voice: bool = True) -> None:
        """Apply changed settings."""
        threading.Thread(target=self._load, args=(voice,), daemon=True, name="load").start()

    def log(self, text: str) -> None:
        print(text, flush=True)

    def _shared_model(self) -> Model:
        """One model object as long as the settings stay the same, so its connection stays open."""
        s = self.settings
        key = get_key(s.provider) if s.mode == "online" else ""
        wanted = (s.mode, s.provider, s.online_model, s.offline_model, key)
        if not self._model or self._model[0] != wanted:
            self._model = (wanted, Model(s.config(), key))
        return self._model[1]

    def _mic(self, state: str) -> None:
        self.emit("mic", state=state)
        if state == "listening" and self.listener:
            title = self._desktop.title().lower() if self._desktop else ""
            playing = "chess" in title or "schach" in title or time.monotonic() - self.memory.used < 900
            self.listener.hint(CHESS_WORDS if playing else None)
        if state == "listening" and self._model and self.settings.mode == "online":
            threading.Thread(target=self._model[1].prepare, daemon=True).start()

    # --- input from the user ---

    def submit(self, text: str) -> None:
        self.session.hear(text)

    def stop(self) -> None:
        self.session.hear("stop")

    def tap(self) -> None:
        if self.listener:
            self.listener.tap()
        else:
            self.emit("notice", text="The microphone isn't ready yet. You can type instead.")

    # --- workers ---

    def _load(self, voice: bool) -> None:
        """Ears first: instant commands work within seconds, while the big model is still waking up."""
        with self._voice_lock:
            ok = True
            self._load_planner()
            if voice:
                self.emit("loading", text="Getting ready to listen")
                ok = self._load_voice()
            if ok:
                self.emit("ready")
            self._load_model()

    def _load_planner(self) -> None:
        if self.planner is None:
            try:
                started = time.monotonic()
                self.planner = Planner()
                self.log(f"small planner ready after {time.monotonic() - started:.1f}s")
            except Exception as e:  # without it the large model does the planning
                self.log(f"no small planner: {e}")

    def _load_model(self) -> bool:
        s = self.settings
        if s.mode == "offline" and self._warm != s.offline_model:
            self.log("waking the offline model")
            started = time.monotonic()
            from . import doctor
            if doctor.ollama_state() == "installed":
                doctor.start_ollama()
                for _ in range(40):
                    if doctor.ollama_state() == "running":
                        break
                    time.sleep(0.5)
            try:
                self._make_model().warm_up(SYSTEM)
                self._warm = s.offline_model
                self.log(f"the offline model is awake after {time.monotonic() - started:.0f}s")
            except ModelError as e:
                self.log(str(e))
                self.emit("notice", text="The offline model isn't set up yet. Open settings to install it.")
                return False
        return True

    def _load_voice(self) -> bool:
        from .takeover import Takeover
        from .voice import Listener, Speaker, Transcriber
        cfg = self.settings.config().voice
        if self.takeover:
            self.takeover.stop()
        if self.listener:
            self.listener.stop()
            self.listener = None
        if cfg.speak and not self.speaker:
            self.speaker = Speaker()
        ok = True
        try:
            listener = Listener(cfg, Transcriber(cfg), self.session.hear, lambda: self.session.expecting,
                                lambda: bool(self.speaker and self.speaker.speaking.is_set()), self.log,
                                on_level=lambda v: self.emit("level", value=v),
                                on_state=self._mic)
            listener.start()
            self.listener = listener
        except Exception as e:  # no microphone, or the speech model isn't downloaded: typing still works
            self.log(f"voice unavailable: {e}")
            self.emit("notice", text="Voice isn't ready. Type to me, or check settings.")
            ok = False
        ptt = lambda held: self.listener and self.listener.push_to_talk(held)
        self.takeover = Takeover(self.session.takeover, cfg.ptt_key, ptt)
        self.takeover.start()
        return ok

    def _event(self, kind: str, **data) -> None:
        if kind == "timer":
            timer = threading.Timer(data["seconds"], self._ring, [data["text"]])
            timer.daemon = True
            timer.start()
        else:
            self.emit(kind, **data)

    def sleep(self) -> None:
        if self.listener and not self.listener.muted:
            self.listener.mute(True)

    def shut_down(self) -> None:
        """Free the memory the offline model occupies, which Ollama would otherwise keep for half an hour."""
        if self.takeover:
            self.takeover.stop()
        self.session.hear("stop")
        if self._warm:
            worker = threading.Thread(target=self._unload, daemon=True)
            worker.start()
            worker.join(2)

    def _unload(self) -> None:
        try:
            Model(Settings(offline_model=self._warm).config()).unload()
        except ModelError as e:
            self.log(str(e))

    def _ring(self, what: str) -> None:
        text = f"Reminder: {what}." if what else "Time's up."
        self.emit("notice", text=text)
        self._say(text)

    def _say(self, text: str) -> None:
        self.log(f"> {text}")
        if self.speaker and self.settings.speak:
            self.speaker.say(text)

    def _agent_loop(self) -> None:
        desktop = self._desktop = self._make_desktop()
        threading.Thread(target=desktop.load_apps, daemon=True).start()
        while True:
            try:
                task = self.session.tasks.get(timeout=0.5)
            except queue.Empty:
                continue
            desktop.own_windows = self.own_windows
            self.emit("started", text=task)
            started = time.monotonic()
            try:
                agent = Agent(self.settings.config(), desktop, self._make_model(), self.session,
                              self._say, self.log, self._event, self.memory, self.shared, self.planner)
                result = agent.run(task)
            except Exception as e:  # whatever breaks, the assistant stays alive for the next command
                self.log(f"task failed: {e!r}")
                result = "Something went wrong with that. Please try again."
            self.log(f"task took {time.monotonic() - started:.1f}s")
            self.shared.recent = [*self.shared.recent[-19:], f"{task!r} -> {result!r}"]
            self.emit("finished", text=result, dictating=self.shared.dictating, answer=result == self.shared.answer != "")

