"""Deterministic checks that run outside the model, so nothing it reads can talk it past them."""
from __future__ import annotations

import re

from .actions import Action
from .desktop import Context

RISKY = ["send", "submit", "post", "publish", "tweet", "share", "delete", "remove", "erase", "discard",
         "don't save", "don’t save", "empty recycle bin", "pay", "buy", "purchase", "order", "checkout",
         "check out", "transfer", "confirm", "install", "uninstall", "reset", "shut down",
         "restart", "sign out", "log out", "accept", "agree", "allow", "authorize", "grant", "overwrite",
         "replace",
         "senden", "absenden", "löschen", "entfernen", "kaufen", "bestellen", "bezahlen", "zahlen", "überweisen",
         "bestätigen", "akzeptieren", "zustimmen", "installieren", "deinstallieren", "veröffentlichen", "posten",
         "herunterfahren", "neu starten", "abmelden", "zurücksetzen", "ersetzen", "nicht speichern", "zulassen",
         "ارسال", "حذف", "پاک کردن", "خرید", "پرداخت", "سفارش", "انتقال", "تایید", "تأیید", "نصب", "انتشار"]
SHELLS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe",
          "openconsole.exe", "wsl.exe", "bash.exe", "regedit.exe", "mmc.exe"}
SHELL_APPS = re.compile(r"\b(terminal|powershell|command prompt|cmd|registry editor|regedit|wsl|ubuntu|bash)\b", re.I)
MESSAGING = re.compile(r"\b(slack|teams|discord|whatsapp|telegram|signal|messenger|outlook|gmail|mail|"
                       r"thunderbird|messages|chat|chatgpt|instagram|linkedin|facebook)\b", re.I)


class Policy:
    def __init__(self, extra_words: list[str] = ()):
        words = "|".join(re.escape(w) for w in [*RISKY, *extra_words])
        self._risky = re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.I)

    def blocked(self, a: Action, ctx: Context, field_is_password: bool = False) -> str | None:
        """Never allowed, even with confirmation."""
        if a.type == "type" and (field_is_password or (a.id is None and ctx.focused_password)):
            return "I don't type into password fields"
        return None

    def needs_ok(self, a: Action, ctx: Context, label: str = "") -> str | None:
        """What to ask the user first, or None if the action can just run."""
        shell = ctx.process.lower() in SHELLS or ctx.title.strip().lower() == "run"
        if a.type in ("click", "double_click"):
            for text in (label, a.target):
                if self._risky.search(text) or (ctx.process.lower() == "explorer.exe" and "format" in text.lower()):
                    return f'click "{text}"'
        elif a.type == "open_app" and SHELL_APPS.search(a.text):
            return f"open {a.text}"
        elif a.type == "type":
            if shell:
                return f"type {a.text!r} into {ctx.title or ctx.process}"
            if "\n" in a.text and self._messaging(ctx):
                return f"type and send a message in {ctx.title}"
        elif a.type == "key":
            return self._key(a, ctx, shell)
        return None

    def _messaging(self, ctx: Context) -> bool:
        return bool(MESSAGING.search(ctx.title) or MESSAGING.search(ctx.process.replace(".exe", "")))

    def _key(self, a: Action, ctx: Context, shell: bool) -> str | None:
        combo, keys = "+".join(a.keys), set(a.keys)
        if keys & {"enter", "space"} and self._risky.search(ctx.focused):
            return f'press {combo} on "{ctx.focused}"'
        if "enter" in keys:
            if shell:
                return f"run the command in {ctx.title or ctx.process}"
            if "ctrl" in keys or self._messaging(ctx):
                return f"press {combo} in {ctx.title}, which may send something"
        if "delete" in keys and ("shift" in keys or ctx.process.lower() == "explorer.exe" or self._messaging(ctx)):
            return f"press {combo} in {ctx.title}, which may delete something"
        if keys in ({"win", "r"}, {"win", "x"}):
            return f"press {combo}"
        return None
