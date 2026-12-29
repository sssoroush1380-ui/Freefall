"""Routes what the user says (or does) to the running task."""
from __future__ import annotations

import queue
import re
import threading

STOP = {"stop", "stop it", "cancel", "abort", "halt", "stop now", "never mind", "nevermind",
        "stopp", "halt an", "abbrechen", "aufhören",
        "بس", "بسه", "توقف", "بایست", "وایسا", "صبر کن", "لغو", "ایست"}
YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go ahead", "do it", "yes please",
       "yes do it", "yes go ahead",
       "ja", "ja bitte", "klar", "mach das",
       "بله", "آره", "باشه", "بله لطفا", "انجام بده"}


def normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())


def is_stop(text: str) -> bool:
    return normalise(text) in STOP


def is_yes(text: str) -> bool:
    """Exact phrases only: anything unclear counts as a no."""
    return normalise(text) in YES


class Session:
    def __init__(self):
        self.tasks: queue.Queue[str] = queue.Queue()
        self.cancel = threading.Event()
        self.reason = ""
        self._notes: queue.Queue[str] = queue.Queue()
        self._answers: queue.Queue[str] = queue.Queue()
        self._busy = self._waiting = False
        self.attentive = False  # dictating, or numbers are showing: every word counts, even a short one
        self._lock = threading.Lock()

    @property
    def waiting(self) -> bool:
        """A question is open."""
        return self._waiting

    @property
    def expecting(self) -> bool:
        """True when speech needs no wake word: a task is running or asked something."""
        return self._busy or self.attentive

    def begin(self) -> None:
        with self._lock:
            self.cancel.clear()
            self.reason = ""
            self._notes, self._answers = queue.Queue(), queue.Queue()
            self._busy = True

    def end(self) -> None:
        with self._lock:
            self._busy = self._waiting = False

    def hear(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        with self._lock:
            if is_stop(text):
                if self._busy:
                    self._stop("you said stop")
                elif self.attentive:
                    self.tasks.put(text)  # ends dictation, or hides the numbers
            elif self._waiting:
                self._answers.put(text)
            elif self._busy:
                self._notes.put(text)
            else:
                self.tasks.put(text)

    def takeover(self) -> None:
        """Physical mouse or keyboard use. Ignored while a question is open: the user may be checking."""
        with self._lock:
            if self._busy and not self._waiting:
                self._stop("you took over")

    def _stop(self, reason: str) -> None:
        if not self.cancel.is_set():
            self.reason = reason
            self.cancel.set()

    def notes(self) -> list[str]:
        out = []
        while not self._notes.empty():
            out.append(self._notes.get())
        return out

    def open_question(self) -> None:
        with self._lock:
            self._waiting = True

    def answer(self, timeout: float = 60) -> str | None:
        """Wait for a reply. None on timeout or stop."""
        waited = 0.0
        try:
            while waited < timeout and not self.cancel.is_set():
                try:
                    return self._answers.get(timeout=0.05)
                except queue.Empty:
                    waited += 0.05
            return None
        finally:
            with self._lock:
                self._waiting = False
