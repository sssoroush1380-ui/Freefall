"""The small action language the model answers in."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

TYPES = ["click", "double_click", "right_click", "drag", "type", "key", "scroll",
         "open_app", "wait", "show", "look", "ask", "done", "ignore"]
MAX_BATCH = 8

NAMED_KEYS = {
    "enter", "tab", "esc", "space", "backspace", "delete", "insert", "home", "end",
    "pageup", "pagedown", "up", "down", "left", "right", "ctrl", "alt", "shift", "win",
    "volumeup", "volumedown", "volumemute", "playpause", "nexttrack", "previoustrack", "printscreen", "plus", "minus",
    *(f"f{i}" for i in range(1, 13)),
}
KEY_ALIASES = {"escape": "esc", "return": "enter", "control": "ctrl", "windows": "win", "del": "delete",
               "page_up": "pageup", "page_down": "pagedown", "spacebar": "space"}

_TEXT = {"type": "string", "minLength": 1}
_ID = {"type": "integer"}
_PER_MILLE = {"type": "integer", "minimum": 0, "maximum": 1000}
_CLICKS = ["click", "double_click", "right_click"]


def _form(types: list[str], optional: dict | None = None, **required) -> dict:
    return {"type": "object", "properties": {"type": {"type": "string", "enum": types}, **required, **(optional or {})},
            "required": ["type", *required], "additionalProperties": False}


# One form per kind of action, so a model held to this schema can't leave out what the action needs.
# target comes before id: naming the element first makes the id more accurate.
SCHEMA = {
    "type": "object",
    "properties": {
        "thought": {"type": "string", "maxLength": 100},
        "actions": {
            "type": "array", "minItems": 1, "maxItems": MAX_BATCH,
            "items": {"anyOf": [
                _form(_CLICKS, target=_TEXT, id=_ID),
                _form(_CLICKS, target=_TEXT, x=_PER_MILLE, y=_PER_MILLE),
                _form(["drag"], target=_TEXT, x=_PER_MILLE, y=_PER_MILLE, x2=_PER_MILLE, y2=_PER_MILLE),
                _form(["type"], {"id": _ID}, text=_TEXT),
                _form(["key"], keys=_TEXT),
                _form(["scroll"], direction={"type": "string", "enum": ["up", "down"]}),
                _form(["show"], target=_TEXT, id=_ID, text=_TEXT),
                _form(["open_app", "ask", "done"], text=_TEXT),
                _form(["wait", "look", "ignore"]),
            ]},
        },
    },
    "required": ["thought", "actions"],
}


class BadAction(ValueError):
    """The model's answer can't be used; the message is fed back to it."""


@dataclass
class Action:
    type: str
    id: int | None = None
    x: int | None = None
    y: int | None = None
    x2: int | None = None
    y2: int | None = None
    target: str = ""
    text: str = ""
    keys: tuple[str, ...] = ()
    direction: str = "down"

    def __str__(self) -> str:
        where = f"[{self.id}]" if self.id is not None else (
            f"({self.x},{self.y})" if self.x is not None else "")
        what = "+".join(self.keys) or (repr(self.text) if self.text else "")
        extra = self.direction if self.type == "scroll" else self.target
        return " ".join(p for p in (self.type, where, what, extra) if p)


def parse_keys(value: str) -> tuple[str, ...]:
    keys = tuple(KEY_ALIASES.get(k, k) for k in value.lower().replace(" ", "").split("+"))
    for k in keys:
        if k not in NAMED_KEYS and not (len(k) == 1 and k.isascii() and k.isprintable()):
            raise BadAction(f"unknown key {k!r}; write combinations like ctrl+s")
    return keys


def _action(raw: object) -> Action:
    if not isinstance(raw, dict) or raw.get("type") not in TYPES:
        raise BadAction(f"each action needs a type from {TYPES}")
    a = Action(type=raw["type"])
    for name in ("id", "x", "y", "x2", "y2"):
        v = raw.get(name)
        if v is not None:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise BadAction(f"{name} must be a number")
            setattr(a, name, int(v))
    a.target, a.text = str(raw.get("target") or ""), str(raw.get("text") or "")
    a.direction = "up" if raw.get("direction") == "up" else "down"
    if a.type in ("click", "double_click", "right_click", "show"):
        if a.id is None and not a.target and (a.x is None or a.y is None):
            raise BadAction(f"{a.type} needs an element id, or x and y from 0 to 1000")
        if a.x is not None and a.y is not None and not (0 <= a.x <= 1000 and 0 <= a.y <= 1000):
            raise BadAction("x and y must be from 0 to 1000")
    if a.type == "drag" and not all(v is not None and 0 <= v <= 1000 for v in (a.x, a.y, a.x2, a.y2)):
        raise BadAction("drag needs x, y, x2 and y2 from 0 to 1000")
    if a.type in ("type", "open_app", "ask", "done") and not a.text:
        raise BadAction(f"{a.type} needs text")
    if a.type == "key":
        a.keys = parse_keys(str(raw.get("keys") or raw.get("text") or ""))
        a.text = ""
    return a


def parse(answer: str) -> tuple[str, list[Action]]:
    start, end = answer.find("{"), answer.rfind("}")
    try:
        data = json.loads(answer[start:end + 1])
    except ValueError:
        raise BadAction("the answer was not valid JSON") from None
    raw = data.get("actions")
    if not isinstance(raw, list) or not raw:
        raise BadAction("actions must be a non-empty list")
    return str(data.get("thought", "")), [_action(r) for r in raw[:MAX_BATCH]]


STEPS = ["open", "web", "search", "switch", "click", "type", "press", "scroll", "wait", "chess", "screen", "say", "ignore"]
PLAN = {
    "type": "object",
    "properties": {"steps": {"type": "array", "minItems": 1, "maxItems": MAX_BATCH, "items": {
        "type": "object", "properties": {"do": {"type": "string", "enum": STEPS}, "what": {"type": "string"}},
        "required": ["do", "what"], "additionalProperties": False}}},
    "required": ["steps"],
}


def objects(chunks, key: str) -> Iterator[dict]:
    """Yield each object of a JSON list the moment it is complete, while the model is still writing the rest."""
    text, position, count = "", -1, 0
    decoder = json.JSONDecoder()
    for chunk in chunks:
        text += chunk
        if position < 0:
            m = re.search(rf'"{key}"\s*:\s*\[', text)
            if not m:
                continue
            position = m.end()
        while count < MAX_BATCH:
            while position < len(text) and text[position] in " \t\r\n,":
                position += 1
            if position >= len(text) or text[position] == "]":
                break
            try:
                raw, position = decoder.raw_decode(text, position)
            except ValueError:
                break  # not finished yet
            count += 1
            yield raw
    if not count:
        raise BadAction(f"{key} must be a non-empty list in valid JSON")


def stream(chunks) -> Iterator[Action]:
    for raw in objects(chunks, "actions"):
        yield _action(raw)
