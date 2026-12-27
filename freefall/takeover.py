"""Tells the user's own mouse and keyboard apart from the agent's, and handles push-to-talk."""
from __future__ import annotations

import time
from typing import Callable

from pynput import keyboard, mouse

LLMHF_INJECTED, LLKHF_INJECTED = 0x01 | 0x02, 0x10 | 0x02
MOVE_THRESHOLD, MOVE_TIME = 160, 0.7  # pixels within seconds: a real grab, not a hand resting on the touchpad


class Takeover:
    def __init__(self, on_user: Callable[[], None], ptt_key: str = "", on_ptt: Callable[[bool], None] | None = None):
        self._on_user, self._on_ptt = on_user, on_ptt
        self._ptt = getattr(keyboard.Key, ptt_key) if ptt_key else None
        self._held = False
        self._origin: tuple[int, int] | None = None
        self._since = 0.0
        self._mouse = mouse.Listener(on_move=self._moved, on_click=lambda *a: self._on_user(),
                                     on_scroll=lambda *a: self._on_user(),
                                     win32_event_filter=lambda msg, d: self._mouse_filter(d))
        self._keys = keyboard.Listener(on_press=self._pressed, on_release=self._released,
                                       win32_event_filter=lambda msg, d: not d.flags & LLKHF_INJECTED)

    def _mouse_filter(self, data) -> bool:
        if data.flags & LLMHF_INJECTED:
            self._origin = None  # the agent moved the pointer: measure the user's movement from there
            return False
        return True

    def _moved(self, x, y, *_):
        now = time.monotonic()
        if self._origin is None or now - self._since > MOVE_TIME:
            self._origin, self._since = (x, y), now
        elif abs(x - self._origin[0]) + abs(y - self._origin[1]) > MOVE_THRESHOLD:
            self._origin = None
            self._on_user()

    def _pressed(self, key, *_):
        if self._ptt is not None and key == self._ptt:
            if not self._held:  # held keys repeat
                self._held = True
                self._on_ptt(True)
        else:
            self._on_user()

    def _released(self, key, *_):
        if self._ptt is not None and key == self._ptt:
            self._held = False
            self._on_ptt(False)

    def start(self) -> None:
        self._mouse.start()
        self._keys.start()

    def stop(self) -> None:
        self._mouse.stop()
        self._keys.stop()
