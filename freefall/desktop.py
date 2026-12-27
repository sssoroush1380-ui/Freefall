"""What the agent needs from a desktop. windows.py implements it; tests use a fake."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Element:
    id: int
    role: str
    name: str
    rect: tuple[int, int, int, int]  # left, top, right, bottom in physical pixels
    password: bool = False
    value: str | None = None  # what a field contains; None if unknown

    @property
    def center(self) -> tuple[int, int]:
        l, t, r, b = self.rect
        return (l + r) // 2, (t + b) // 2

    def contains(self, x: int, y: int) -> bool:
        l, t, r, b = self.rect
        return l <= x < r and t <= y < b


@dataclass
class Context:
    """Cheap live facts, re-read before every single action."""
    window: int = 0
    title: str = ""
    process: str = ""
    focused: str = ""
    focused_password: bool = False


@dataclass
class Observation:
    context: Context
    elements: list[Element] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    screen: tuple[int, int, int, int] = (0, 0, 1920, 1080)

    def element(self, id: int) -> Element | None:
        return next((e for e in self.elements if e.id == id), None)

    def resolve(self, id: int | None, target: str) -> Element | None:
        """The element meant by id. If the target names exactly one other element, the name wins:
        models mix up ids and labels, such as [5] and a button called "5"."""
        chosen, want = self.element(id), target.strip().strip('"').lower()
        if want and not (chosen and chosen.name.lower() == want):
            named = [e for e in self.elements if e.name.lower() == want]
            if len(named) == 1:
                return named[0]
        return chosen

    def at(self, x: int, y: int) -> Element | None:
        hits = [e for e in self.elements if e.contains(x, y)]
        return min(hits, key=lambda e: (e.rect[2] - e.rect[0]) * (e.rect[3] - e.rect[1]), default=None)

    def describe(self, limit: int = 1000, about: str = "") -> str:
        """With a limit, what the task mentions comes first, whatever its place in the window."""
        c, shown = self.context, self.elements
        if len(shown) > limit:
            words = {w for w in re.findall(r"\w{3,}", about.lower())}
            fits = [e for e in shown if words & set(re.findall(r"\w{3,}", e.name.lower()))][:limit // 2]
            page = next((i for i, e in enumerate(shown) if e.role == "Document"), 0)  # in a browser: the page, not the toolbar
            rest = [e for e in [*shown[page:], *shown[:page]] if e not in fits]
            shown = fits + rest[:limit - len(fits)]
        lines = [f'Window: "{c.title}" ({c.process})', f'Focused: "{c.focused}"', "Elements:"]
        lines += [f'[{e.id}] {e.role} "{e.name}"' + (" (password)" if e.password else "")
                  + (f" contains {json.dumps(e.value, ensure_ascii=False)}" if e.value is not None else "")
                  for e in shown] or ["(none reported by this app)"]
        if len(self.elements) > limit:
            lines.append(f"(and {len(self.elements) - limit} more)")
        if self.texts:
            lines += ["Visible text:"] + [f"- {t}" for t in self.texts[:limit]]
        return "\n".join(lines)


class Desktop(Protocol):
    def context(self) -> Context: ...
    def observe(self) -> Observation: ...
    def screenshot(self, screen: tuple[int, int, int, int]) -> bytes: ...  # JPEG
    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None: ...
    def drag(self, x: int, y: int, x2: int, y2: int) -> None: ...
    def pixels(self, screen: tuple[int, int, int, int]): ...  # RGB array, full size
    def type_text(self, text: str) -> None: ...
    def press(self, keys: list[str]) -> None: ...
    def scroll(self, amount: int) -> None: ...
    def open_url(self, url: str, browser: str = "") -> None: ...
    def switch_to(self, name: str) -> bool: ...
    def minimize(self) -> None: ...
    def selected_text(self) -> str: ...
    def open_app(self, name: str) -> str | None: ...  # name launched, or None
