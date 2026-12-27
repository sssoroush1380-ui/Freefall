"""Freefall's own small AI: turns free speech into steps in a fraction of a second, on the processor, without Ollama.
How it was made: training/. What it writes: training/FORMAT.md."""
from __future__ import annotations

import difflib
import re
import threading
from pathlib import Path

import numpy as np

from .instant import Command, from_plan

FOLDER = Path(__file__).with_name("planner")
SURE = 0.60  # below this the large model is asked instead; chosen on the first two exams

HEAD = 256  # the size of one attention head in this model


class Planner:
    def __init__(self, folder: Path = FOLDER, threads: int = 0):
        import os

        import onnxruntime
        from tokenizers import Tokenizer
        self._tokens = Tokenizer.from_file(str(folder / "tokenizer.json"))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads or max(2, min(6, (os.cpu_count() or 4) // 2))
        options.log_severity_level = 3
        self._net = onnxruntime.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self._memory = {i.name: i for i in self._net.get_inputs() if i.name.startswith("past")}
        self._outputs = [o.name for o in self._net.get_outputs()]
        self._inputs = {i.name for i in self._net.get_inputs()}
        self._end = {self._tokens.token_to_id(t) for t in ("<end_of_turn>", "<eos>")} - {None}
        self._lock = threading.Lock()
        self.plan("", "", "open word")  # the first run is slow: get it over with

    @staticmethod
    def prompt(front: str, title: str, said: str) -> str:
        return f"{front} | {title[:40]} | {said}\n"

    def plan(self, front: str, title: str, said: str) -> tuple[list[str], float]:
        """The steps, and how sure the model is of its least certain word (0 to 1)."""
        text = self.prompt(front.lower().removesuffix(".exe"), title, " ".join(said.split())[:400])
        ids = self._tokens.encode(text, add_special_tokens=False).ids
        with self._lock:
            out, sure = self._write(ids, 90)
        steps = [faithful(s.strip(" "), said) for s in self._tokens.decode(out).split("\n") if s.strip()]
        if not re.search(r"\b(twice|again|times|more|two|three|four|paragraph)\b|mal\b|بار", said.lower()):
            steps = [s for i, s in enumerate(steps) if i == 0 or s != steps[i - 1] or s == "press enter"]  # a stutter
        return steps, sure

    def _write(self, ids: list[int], most: int) -> tuple[list[int], float]:
        past = {}
        for name, i in self._memory.items():
            width = i.shape[3] if isinstance(i.shape[3], int) else HEAD
            shape = [1, i.shape[1], 0, width]  # nothing read yet
            past[name] = np.zeros(shape, np.float32)
        feed, length, out, sure = np.array([ids], np.int64), len(ids), [], 1.0
        while len(out) < most:
            given = {"input_ids": feed, "attention_mask": np.ones((1, length), np.int64), **past}
            if "position_ids" in self._inputs:
                given["position_ids"] = np.arange(length - feed.shape[1], length, dtype=np.int64)[None]
            result = dict(zip(self._outputs, self._net.run(None, given)))
            scores = result["logits"][0, -1].astype(np.float64)
            best = int(scores.argmax())
            sure = min(sure, 1 / float(np.exp(np.clip(scores - scores[best], -50, 0)).sum()))
            if best in self._end:
                break
            out.append(best)
            past = {name: result[name.replace("past_key_values", "present")] for name in past}
            feed, length = np.array([[best]], np.int64), length + 1
        return out, sure


def faithful(step: str, said: str) -> str:
    """What is typed, searched or left to do must consist of words that were said: "tax" becomes "Taxes" again."""
    do, _, what = step.partition(" ")
    if do not in ("type", "screen", "search", "timer"):
        return step
    head, what = (what.split(": ", 1)[0] + ": ", what.split(": ", 1)[1]) if do in ("search", "timer") and ": " in what else ("", what)
    heard = re.findall(r"[^\W_]+(?:['\u200c-][^\W_]+)*", said)
    known = {w.lower(): w for w in heard}

    def mend(m: re.Match) -> str:
        w = m[0]
        if w.lower() in known or w.isdigit():
            return w
        near = difflib.get_close_matches(w.lower(), [k for k in known if len(k) > 3], 1, 0.7 if do == "search" else 0.6)
        return known[near[0]] if near else w
    return f"{do} {head}" + re.sub(r"[^\W_]+(?:['\u200c-][^\W_]+)*", mend, what)


def command(step: str) -> Command | None:
    """One line of the small model as a command. None if it makes no sense."""
    do, _, what = step.partition(" ")
    what = what.strip()
    if do in ("open", "web", "switch", "click", "press", "search"):
        return from_plan({"do": do, "what": what}) if what else None
    if do == "type":
        return Command("type", what.replace("\\n", "\n")) if what else None
    if do == "scroll" and what in ("up", "down"):
        return Command("scroll", what)
    if do == "volume" and what in ("up", "down", "mute"):
        return Command("key", "volumemute") if what == "mute" else Command("volume", "volume" + what)
    if do == "timer":
        length, _, about = what.partition(": ")
        n = seconds(length)
        return Command("timer", str(n), about.strip()) if n and n <= 86400 else None
    if do == "selection":
        return selection(what)
    if do == "numbers":
        return Command("numbers")
    if do in ("dictate", "time", "date", "minimize", "quit", "sleep"):
        return Command(do, "ask" if do == "quit" else "")  # leaving is confirmed
    return None


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
         "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn",
         "صفر یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده")
_TENS = ("twenty thirty forty fifty sixty seventy eighty ninety", "zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig", "بیست سی چهل پنجاه شصت هفتاد هشتاد نود")
_NUMBERS = {w: i for row in _ONES for i, w in enumerate(row.split())} | {w: 10 * i for row in _TENS for i, w in enumerate(row.split(), 2)}
_NUMBERS |= {f"{one}und{ten}": 10 * t + o for t, ten in enumerate(_TENS[1].split(), 2) for o, one in enumerate(["ein", *_ONES[1].split()[2:10]], 1)}
_NUMBERS |= {w: 1 for w in ("a", "an", "ein", "eine", "einer", "einen", "یه")} | {"couple": 2, "paar": 2, "half": 0.5, "halbe": 0.5, "halben": 0.5, "نیم": 0.5, "anderthalb": 1.5,
                                                                            "quarter": 0.25, "quarters": 0.25, "ربع": 15, "dreissig": 30}
_UNITS = {"second": 1, "sec": 1, "sekunde": 1, "ثانیه": 1, "minute": 60, "min": 60, "دقیقه": 60, "hour": 3600, "stunde": 3600, "ساعت": 3600}


def seconds(text: str) -> float:
    """"twelve minutes", "an hour and a half", "einer Viertelstunde", "نیم ساعت". 0 if it can't be read."""
    t = text.lower().replace("-", " ").replace("viertelstunde", "quarter stunde").replace("dreiviertel", "three quarters")
    t = t.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    total, number, unit = 0.0, None, 0
    for w in re.findall(r"\d+(?:[.,]\d+)?|[^\W\d]+", t):
        size = next((s for u, s in _UNITS.items() if w == u or w.startswith(u) and len(w) <= len(u) + 2), 0)
        if size:
            total += (1 if number is None else number) * size
            number, unit = None, size
        elif w[0].isdigit():
            number = (number or 0) + float(w.replace(",", "."))
        elif w in _NUMBERS:
            v = _NUMBERS[w]
            if v == 0.5 and number not in (None, 1) or v == 1 and number is not None:  # "two and a half", "twenty one", "and a"
                number += v if v == 0.5 or number >= 20 and w not in ("a", "an") else 0
            elif v == 0.25 and number is not None:  # "three quarters", "a quarter"
                number *= v
            elif v == 0.5 and number == 1 and unit == 0 and " and a half" in t:
                number = 1.5
            else:
                number = (number or 0) + v if v >= 2 and number and number >= 20 else v
        elif w == "ربع":
            total += 900
    if number is not None and unit:  # "an hour and a half"
        total += number * unit if number < 1 else 0
    if "ربع" in t and not total:  # a quarter of an hour
        total = 900.0
    return float(total)


def selection(what: str) -> Command | None:
    kind, _, more = what.partition(" ")
    own = " Answer with the new text only, in its own language."
    wish = {"translate": f"Translate the text into {(more or 'english').capitalize()}. Answer with the translation only.",
            "explain": "Explain the text briefly in plain language.", "summarize": "Summarise the text in at most four short sentences.",
            "correct": "Correct spelling and grammar, change nothing else." + own, "shorten": "Make the text shorter and keep its meaning." + own,
            "rephrase": f"Rephrase the text{', ' + more if more else ''} and keep its meaning." + own}.get(kind)
    return Command("ask", wish) if wish else None


def chess_words(what: str) -> str:
    """"e2e4", "knight f3", "castle short" as words chess.parse understands; "" means: choose a move yourself."""
    if what == "choose":
        return ""
    if m := re.fullmatch(r"([a-h][1-8])([a-h][1-8])", what):
        return f"{m[1]} to {m[2]}"
    return {"castle short": "castle kingside", "castle long": "castle queenside"}.get(what, what)


__all__ = ["Planner", "command", "chess_words", "SURE"]
