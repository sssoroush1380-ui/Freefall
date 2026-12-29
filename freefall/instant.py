"""Commands that need no AI model: understood by rules, carried out at once, offline, and always the same way."""
from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import quote_plus

from .actions import BadAction, parse_keys
from .session import normalise


@dataclass(frozen=True)
class Command:
    kind: str
    arg: str = ""
    extra: str = ""
    browser: str = ""


BROWSERS = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge", "firefox": "firefox",
            "brave": "brave", "opera": "opera"}
_FILLERS = re.compile(
    r"^(?:(?:please|hey|hi|hello|okay|ok|so|now|then|and|and then|well|um+|uh+|alright|freefall|computer|just|quickly|also|bitte|لطفا)[, ]+"
    r"|(?:can|could|would|will) you (?:please )?(?:just )?|i (?:want|need|would like) (?:you )?to |i'd like (?:you )?to |i wanna "
    r"|let's |go ahead and |try to |help me (?:to )?)", re.I)
_TRAILERS = re.compile(r"[, ]+(?:please|for me|now|right now|thanks|thank you|bitte|لطفا)$", re.I)


def clean(text: str) -> str:
    """People don't talk in commands: take away the politeness around them."""
    text = text.replace("\u200c", " ").strip().rstrip(".!?،؟").strip()
    while True:
        shorter = _TRAILERS.sub("", _FILLERS.sub("", text, 1), 1).strip()
        if shorter == text or not shorter:
            return text
        text = shorter


KEYS = {
    "copy": "ctrl+c", "copy that": "ctrl+c", "copy this": "ctrl+c", "paste": "ctrl+v", "paste it": "ctrl+v", "cut": "ctrl+x",
    "undo": "ctrl+z", "undo that": "ctrl+z", "redo": "ctrl+y", "select all": "ctrl+a", "save": "ctrl+s", "save it": "ctrl+s",
    "new tab": "ctrl+t", "open a new tab": "ctrl+t", "open new tab": "ctrl+t", "new window": "ctrl+n", "open a new window": "ctrl+n",
    "close the tab": "ctrl+w", "new document": "ctrl+n", "print": "ctrl+p", "print it": "ctrl+p", "go back a page": "alt+left", "close tab": "ctrl+w", "close this tab": "ctrl+w", "reopen tab": "ctrl+shift+t",
    "next tab": "ctrl+tab", "previous tab": "ctrl+shift+tab", "go back": "alt+left", "go forward": "alt+right",
    "refresh": "f5", "reload": "f5", "close window": "alt+f4", "close the window": "alt+f4", "close this window": "alt+f4",
    "switch window": "alt+tab", "show desktop": "win+d", "zoom in": "ctrl+plus", "zoom out": "ctrl+minus",
    "maximize": "win+up", "maximize window": "win+up", "snap left": "win+left", "snap right": "win+right",
    "window left": "win+left", "window right": "win+right", "full screen": "f11", "next slide": "right",
    "previous slide": "left", "page down": "pagedown", "page up": "pageup", "go to the top": "ctrl+home",
    "go to the bottom": "ctrl+end", "find": "ctrl+f", "bold": "ctrl+b", "italic": "ctrl+i",
    "mute": "volumemute", "unmute": "volumemute", "pause": "playpause", "play": "playpause", "pause the music": "playpause",
    "play music": "playpause", "pause the video": "playpause", "next song": "nexttrack", "next track": "nexttrack",
    "previous song": "previoustrack", "take a screenshot": "win+printscreen", "screenshot": "win+printscreen",
    # German and Persian
    "kopieren": "ctrl+c", "einfügen": "ctrl+v", "rückgängig": "ctrl+z", "speichern": "ctrl+s", "neuer tab": "ctrl+t",
    "zurück": "alt+left", "fenster schließen": "alt+f4",
    "کپی": "ctrl+c", "کپی کن": "ctrl+c", "پیست کن": "ctrl+v", "ذخیره کن": "ctrl+s", "برگرد": "alt+left", "پنجره رو ببند": "alt+f4",
}
SITES = {
    "youtube": "youtube.com", "gmail": "mail.google.com", "google": "google.com", "google drive": "drive.google.com",
    "google maps": "maps.google.com", "maps": "maps.google.com", "google translate": "translate.google.com",
    "google scholar": "scholar.google.com", "pubmed": "pubmed.ncbi.nlm.nih.gov", "wikipedia": "wikipedia.org",
    "whatsapp web": "web.whatsapp.com", "chess.com": "chess.com", "chess com": "chess.com", "chess": "chess.com", "lichess": "lichess.org",
    "github": "github.com", "claude": "claude.ai", "chatgpt": "chatgpt.com", "netflix": "netflix.com",
    "cochrane": "cochranelibrary.com", "clinical trials": "clinicaltrials.gov", "linkedin": "linkedin.com", "outlook web": "outlook.office.com", "google calendar": "calendar.google.com",
    "google docs": "docs.google.com", "instagram": "instagram.com", "facebook": "facebook.com", "twitter": "x.com",
    "telegram web": "web.telegram.org", "amazon": "amazon.com", "spotify web": "open.spotify.com",
}
SEARCH = {
    "google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=",
    "pubmed": "https://pubmed.ncbi.nlm.nih.gov/?term=", "google scholar": "https://scholar.google.com/scholar?q=",
    "scholar": "https://scholar.google.com/scholar?q=", "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "maps": "https://www.google.com/maps/search/", "google maps": "https://www.google.com/maps/search/",
}
_WHERE = "|".join(sorted(map(re.escape, SEARCH), key=len, reverse=True))
_NUMBER = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                      "fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUMBER |= {w: 10 * i for i, w in enumerate("thirty forty fifty sixty seventy eighty ninety".split(), 3)}
_NUMBER |= {"a": 1, "an": 1, "to": 2, "too": 2, "for": 4, "half an": 0.5}
_THIS = r"(?:this|that|it|the selection|the selected text|the text|the page|this text|this paragraph|this sentence)"


def number(text: str) -> int | None:
    """"seven", "click 7", "number twenty three"."""
    words = re.sub(r"^(?:click|press|choose|select|number|on)\b ?", "", re.sub(r"^(?:click|press|choose|select)\b ?", "",
                   normalise(text).replace("-", " "))).split()
    if len(words) == 1 and words[0].isdigit():
        return int(words[0])
    if 1 <= len(words) <= 2 and all(w in _NUMBER for w in words):
        n = sum(_NUMBER[w] for w in words)
        return int(n) if len(words) == 1 or (_NUMBER[words[0]] >= 20 and _NUMBER[words[1]] < 10) else None
    return None


def site(name: str) -> str:
    """The address of a spoken site: "chess dot com", "YouTube", even "chest.com"."""
    n = re.sub(r"\s+(?:website|site|page|homepage)$", "", name.lower().strip()).replace(" dot ", ".")
    n = re.sub(r"^(?:https?://)?(?:www\.)?", "", n)
    if n in SITES:
        return SITES[n]
    known = {k: v for v in SITES.values() for k in (v,)} | SITES
    if close := difflib.get_close_matches(n, [k for k in known if len(k) > 4], 1, 0.87):
        return known[close[0]]
    return n if re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,10}(?:/\S*)?", n) else ""


def parse(text: str) -> Command | None:
    """One whole command, or None if this is something for the model."""
    said = clean(text)
    if m := re.fullmatch(rf"(.+?) (?:in|on|with|using) (?:the )?({'|'.join(sorted(BROWSERS, key=len, reverse=True))})(?: browser)?", said, re.I):
        command = parse(m[1])
        if command and command.kind == "url":
            return replace(command, browser=BROWSERS[m[2].lower()])
    low = said.lower()
    if low in KEYS:
        return Command("key", KEYS[low])
    if m := re.fullmatch(r"scroll (up|down)(?: (a lot|a little|more))?|(runter|hoch) ?scrollen", low):
        return Command("scroll", m[1] or {"runter": "down", "hoch": "up"}[m[3]], m[2] or "")
    if m := re.fullmatch(r"(?:turn (?:the )?)?volume (up|down)|turn (?:it|the volume|the sound) (up|down)|(louder|quieter)|(lauter|leiser)", low):
        up = "up" in (m[1], m[2]) or m[3] == "louder" or m[4] == "lauter"
        return Command("volume", "volumeup" if up else "volumedown")
    if low in ("minimize", "minimize window", "minimize this", "minimize the window", "minimieren"):
        return Command("minimize")
    if m := re.fullmatch(r"(?:press|hit) ([\w+ ]+)", low):
        try:
            return Command("key", "+".join(parse_keys(re.sub(r" (?:plus )?", "+", m[1].strip()))))
        except BadAction:
            pass  # perhaps a button's name
    if low in ("show numbers", "show the numbers", "numbers", "show labels", "zeig nummern", "zeige nummern", "شماره‌ها", "شماره ها"):
        return Command("numbers")
    if low in ("start dictation", "dictate", "dictation", "start dictating", "dictation mode", "take dictation", "diktat",
               "diktat starten", "دیکته", "شروع دیکته"):
        return Command("dictate")
    if low in ("what time is it", "what's the time", "time", "wie spät ist es", "ساعت چنده"):
        return Command("time")
    if low in ("what's the date", "what is the date", "what day is it", "what's today's date"):
        return Command("date")
    if m := re.fullmatch(r"(?:set (?:a |the )?)?(?:timer|alarm) (?:for|of) (half an|\w+) (second|minute|hour)s?|"
                         r"set (?:a |an )?(\w+) (second|minute|hour) timer", low):
        return _timer(m[1] or m[3], m[2] or m[4], "")
    if m := re.fullmatch(r"remind me in (half an|\w+) (second|minute|hour)s? (?:to|about|that) (.+)", said, re.I):
        return _timer(m[1].lower(), m[2].lower(), m[3])
    if m := re.fullmatch(rf"(?:search|look up|find)(?: on)? ({_WHERE}) for (.+)", said, re.I):
        return Command("url", SEARCH[m[1].lower()] + quote_plus(m[2]), f"Searching {m[1]}")
    if m := re.fullmatch(rf"(?:search(?: for)?|look up) (.+?) (?:on|in) ({_WHERE})", said, re.I):
        return Command("url", SEARCH[m[2].lower()] + quote_plus(m[1]), f"Searching {m[2]}")
    if m := re.fullmatch(r"(?:google|search the web for|search the internet for|search online for|search for) (.+)", said, re.I):
        if low not in SITES:
            return Command("url", SEARCH["google"] + quote_plus(m[1]), "Searching Google")
    if m := re.fullmatch(r"(go(?: on)? to|visit|browse(?: to)?|navigate to|take me to|show me|open(?: up)?|pull up|bring up|log ?in ?to|sign in to|öffne|gehe? (?:zu|auf)) "
                         r"(?:the |my )?(?:website |site |page )?(.{3,60})", low):
        address = site(m[2])
        if address and (not m[1].startswith(("open", "pull", "bring", "show")) or "." in m[2] or " dot " in m[2] or re.search(r" (?:web)?site$", m[2])):
            return Command("url", "https://" + address, f"Opening {address}")
    if m := re.fullmatch(r"(?:switch|go|change) to (?:the )?([\w+.\- ]{2,40}?)(?: window| app)?", low):
        if low.startswith(("switch", "change")):
            return Command("switch", m[1])
    if m := re.fullmatch(r"(?:open(?: up)?|launch|start(?: up)?|run|bring up|pull up|fire up|öffne|starte) (?:the |my |den |die |das )?([\w+.\- ]{2,40})|([\w+.\-‌ ]{2,40}?) ?(?:رو |را )?(?:باز کن|رو باز کن)", low):
        name = (m[1] or m[2]).strip()
        if not re.search(r"\b(and|then|in|on|with|from|to|my|a|an|new|file|folder|tab|website|it|this|that|first|last|next|menu|link)\b", name):
            name = re.sub(r" (?:app|application|program|browser)$", "", name)
            return Command("open", "chrome" if name in ("browser", "internet", "web browser") else name)
    if m := re.fullmatch(r"type (.+)", said, re.I | re.S):
        return Command("type", m[1])
    if low in ("insert it", "insert that", "insert the answer", "paste the answer", "put it in", "replace it", "type the answer"):
        return Command("insert")
    if m := re.fullmatch(rf"translate(?: {_THIS})?(?: (?:to|into|in) (\w+))?", low):
        return Command("ask", f"Translate the text into {(m[1] or 'english').capitalize()}. Answer with the translation only.")
    if m := re.fullmatch(rf"(explain|summari[sz]e|simplify|proofread|correct|shorten|rephrase|rewrite|improve) {_THIS}(?: (.+))?", low):
        return Command("ask", {
            "explain": "Explain the text briefly in plain language", "simplify": "Rewrite the text in simple language",
            "summarise": "Summarise the text in at most four short sentences", "summarize": "Summarise the text in at most four short sentences",
            "proofread": "Correct spelling and grammar, change nothing else", "correct": "Correct spelling and grammar, change nothing else",
            "shorten": "Make the text shorter and keep its meaning", "improve": "Improve the style of the text and keep its meaning",
        }.get(m[1], "Rephrase the text and keep its meaning") + (f", {m[2]}" if m[2] else "")
            + ("." if m[1] in ("explain", "summarize", "summarise") else ". Answer with the new text only, in its own language."))
    if m := re.fullmatch(r"when(?:ever)? i say (.+?)(?:,| do| then|, then) (.+)", said, re.I):
        return Command("learn", normalise(m[1]), m[2])
    if m := re.fullmatch(r"forget (?:the )?(?:shortcut |command )(.+)", low):
        return Command("forget", normalise(m[1]))
    if low in ("quit", "exit", "goodbye", "good bye", "bye", "close the program", "end the program"):
        return Command("quit", "ask")  # could be meant for something else
    if low.replace("free fall", "freefall") in ("bye freefall", "goodbye freefall", "quit freefall", "exit freefall", "close freefall",
               "stop freefall", "shut down freefall", "turn yourself off", "end program", "freefall beenden", "خداحافظ"):
        return Command("quit")
    if low in ("stop listening", "pause listening", "go to sleep", "sleep", "mute yourself"):
        return Command("sleep")
    if low in ("report a problem", "report the problem", "make a report", "create a report"):
        return Command("report")
    if low in ("what are my shortcuts", "list my shortcuts", "show my shortcuts"):
        return Command("shortcuts")
    if m := re.fullmatch(r"(double click|right click|click|press|tap|klick|klicke)(?: on| auf)? (?:the )?(.{1,60}?)(?: button| link| tab| menu)?", low):
        if not re.search(r"\b(and|then|first|last|next|second|third|top|bottom|left|right|it|there|that|this)\b", m[2]):
            return Command("click", m[2], m[1])
    return None


def _timer(amount: str, unit: str, what: str) -> Command | None:
    n = float(amount) if amount.isdigit() else _NUMBER.get(amount)
    return Command("timer", str(n * {"second": 1, "minute": 60, "hour": 3600}[unit]), what) if n else None


_SPLIT = re.compile(r"(?:,? and then|,? then|,? and|, |\. ) ?", re.I)


_CORRECTION = re.compile(r"[,.;]* +(?:oh |ah |uh )?(?:no,? wait|wait,? no|no,? sorry|sorry,? i mean(?:t)?|no,? i mean(?:t)?|i mean(?:t)?|actually,? no|or rather|nein,? warte|nein,? doch)[,.]* +", re.I)


def corrected(text: str) -> str:
    """"Open Word, no wait, Excel" means "open Excel". Without this, the first half would already be carried out."""
    if re.match(r"(?:type|write|put|note|tell|say|reply|answer|send|mail|email|text|ask|when|schreib\w*)\b", clean(text), re.I):
        return text  # there the words may be meant to be written
    parts = _CORRECTION.split(text)
    if len(parts) < 2 or not all(p.strip() for p in parts):
        return text
    before, after = parts[-2].strip(), parts[-1].strip()
    if parse(after):
        return after
    first = parse(before)
    if first and first.kind in ("open", "switch", "click") and len(after.split()) <= 4:
        again = f"{ {'open': 'open', 'switch': 'switch to', 'click': 'click'}[first.kind]} {after}"
        if parse(again):
            return again
    if re.search(r"\bi mean", _CORRECTION.search(text)[0], re.I) and "," not in _CORRECTION.search(text)[0]:
        return text  # "the one I mean is on the left"
    return f"{before} no wait {after}"  # for the small model, which has practised exactly this


def split(text: str) -> tuple[Command | None, str]:
    """The first command, and what is left to do after it: "open Notepad and write hello"."""
    text = clean(text)
    if " no wait " in text:
        return None, text  # a change of mind that only a model can sort out
    if command := parse(text):
        return command, ""
    for m in _SPLIT.finditer(text):
        head, tail = text[:m.start()], text[m.end():]
        command = parse(head)
        if command and tail.strip() and command.kind in ("open", "switch", "key", "url", "scroll", "volume", "minimize", "click") \
                and not (command.kind == "url" and command.arg.startswith(tuple(SEARCH.values()))):  # "search for cats and dogs"
            return command, tail
    return None, text


_SMALL = set("""a an the and or then to of in on for with from by at is are be do does did can could would will please me my i you your it its this that
some any open start launch run use go get make want need like just into up out app program window website site browser new now also so if""".split())


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if w not in _SMALL]


def review(step: dict, task: str, front: str, before: list[dict]) -> dict | None:
    """Catch the typical slips of a small model. Returns the step, a better one, or None to leave it out."""
    do, what = str(step.get("do", "")), str(step.get("what", ""))
    low = what.lower().strip()
    if do == "open" and (m := re.match(r"(web|search)\b:? *(.*)", low)):  # "open: web: chess website"
        return review({"do": m[1], "what": m[2]}, task, front, before) if m[2] else None
    if do == "open" and (address := SITES.get(low)):
        return {"do": "web", "what": address}
    if do == "click" and re.match(r"(?:the |my )?(?:selected|selection|highlighted|current|text$)", low):
        return None  # what is selected needs no click
    if do == "open" and low and low in front.lower() and not set(_words(low)) & set(_words(task)):
        return None  # it is already in front, and nobody asked for it
    if do == "search" and low.startswith("google:") and re.search(r" (?:web)?site$", low) and (address := site(low[7:])):
        return {"do": "web", "what": address}  # searching for a site instead of opening it
    if do == "search" and ":" not in what:
        site_before = next((s["what"].split(".")[0] for s in reversed(before) if s.get("do") == "web"), "")
        engine = next((e for e in SEARCH if e in task.lower() or e == site_before), "google")
        return {"do": "search", "what": f"{engine}: {what}"}
    if do in ("type", "say") and what:
        same = difflib.SequenceMatcher(None, _words(what), _words(task)).ratio()
        if same > 0.7 and len(_words(task)) > 3:  # it repeats the request instead of carrying it out
            return {"do": "screen", "what": task} if do == "type" else {"do": "ignore", "what": ""}
    return step


def unfinished(task: str, done: list[dict]) -> bool:
    """Only an app or page was opened, although more was asked for."""
    if any(s["do"] not in ("open", "web", "switch", "wait") for s in done):
        return False
    covered = {w for s in done for w in _words(s["what"].replace(".", " "))}
    return len([w for w in _words(task) if w not in covered and not any(c in w or w in c for c in covered)]) >= 3


def from_plan(step: dict) -> Command | None:
    """A step the model planned, as a command. Loose about how it is written."""
    do, what = str(step.get("do", "")), str(step.get("what", "")).strip()
    low = what.lower()
    if do == "web":
        address = site(low) or (re.sub(r"^https?://", "", what) if re.match(r"https?://[\w-]+(\.[\w-]+)+", low) else "")
        return Command("url", "https://" + address, f"Opening {address}") if address else \
            Command("url", SEARCH["google"] + quote_plus(what), "Searching Google")
    if do == "search":
        engine, _, words = what.partition(":")
        if engine.strip().lower() in SEARCH and words.strip():
            return Command("url", SEARCH[engine.strip().lower()] + quote_plus(words.strip()), f"Searching {engine.strip()}")
        return Command("url", SEARCH["google"] + quote_plus(what), "Searching Google")
    if do == "press":
        try:
            return Command("key", "+".join(parse_keys(what)))
        except BadAction:
            return parse(what)
    if do == "scroll":
        return Command("scroll", "up" if "up" in low else "down")
    if do in ("open", "switch", "click"):
        return Command(do, re.sub(r"^the | (?:button|app|window|link)$", "", low), "click" if do == "click" else "") if what else None
    if do == "type":
        return Command("type", str(step["what"])) if what else None  # line breaks at the ends matter
    return Command(do, what)


def match(name: str, elements: list):
    """The one element a spoken name means, or None if there is none or it isn't clear."""
    squash = lambda t: re.sub(r"[^\w]+", "", t.lower())
    want = squash(name)
    if not want:
        return None
    named = [(squash(e.name), e) for e in elements if e.name]
    for test in (lambda n: n == want, lambda n: n.startswith(want), lambda n: len(want) > 3 and want in n):
        if found := [e for n, e in named if test(n)]:
            return found[0] if len(found) == 1 or len({e.rect for e in found}) == 1 else None
    close = difflib.get_close_matches(want, [n for n, _ in named], 2, 0.8)
    return next(e for n, e in named if n == close[0]) if len(close) == 1 else None


# ---------- dictation

_BREAKS = {"new line": "\n", "newline": "\n", "next line": "\n", "new paragraph": "\n\n", "neue zeile": "\n", "neuer absatz": "\n\n",
           "خط بعد": "\n", "خط جدید": "\n"}
_SCRATCH = {"scratch that", "delete that", "remove that", "streich das", "پاکش کن"}
_END = {"stop dictation", "end dictation", "stop dictating", "finish dictation", "stop", "diktat beenden", "stopp",
        "پایان دیکته", "تمام", "توقف"}


def dictated(text: str) -> tuple[str, str]:
    """(kind, text) where kind is "end", "scratch" or "text"."""
    plain = normalise(text)
    if plain in _END:
        return "end", ""
    if plain in _SCRATCH:
        return "scratch", ""
    if plain in _BREAKS:
        return "text", _BREAKS[plain]
    for words, mark in _BREAKS.items():  # "... of the study. New paragraph. We found ..."
        text = re.sub(rf"[ ,]*\b{words}\b[.,!]? *", mark, text, flags=re.I)
    return "text", text.strip(" ") + ("" if text.endswith("\n") else " ")


# ---------- what lasts from one command to the next

@dataclass
class Shared:
    file: Path | None = None                # where the user's own shortcuts are kept
    dictating: bool = False
    dictated: list[tuple[int, str]] = field(default_factory=list)  # (window, text), for "scratch that"
    numbers: list = field(default_factory=list)                    # elements now shown with a number
    browser: tuple[str, float] = ("", 0.0)  # the one last asked for, and when
    recent: list[str] = field(default_factory=list)  # for a problem report; never written to disk otherwise
    shown_in: object = None                 # the observation those numbers belong to
    answer: str = ""
    shortcuts: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        try:
            data = json.loads(self.file.read_text("utf-8")) if self.file else {}
            self.shortcuts = {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError, AttributeError):
            pass

    def learn(self, phrase: str, task: str | None) -> bool:
        if task is None and phrase not in self.shortcuts:
            return False
        self.shortcuts.pop(phrase, None)
        if task is not None:
            self.shortcuts[phrase] = task
        if self.file:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(self.shortcuts, ensure_ascii=False, indent=2), "utf-8")
        return True
