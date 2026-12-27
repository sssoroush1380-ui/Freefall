"""Scores plans against exam.txt."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from freefall.planner import seconds  # noqa: E402


def load(path=Path(__file__).with_name("exam.txt")) -> list[dict]:
    out = []
    for line in Path(path).read_text("utf-8").splitlines():
        if "=>" not in line or line.startswith("#"):
            continue
        left, right = line.split("=>")
        front, title, said = (x.strip() for x in left.split("|"))
        out.append({"front": front, "title": title, "said": said,
                    "accept": [[s.strip() for s in plan.split(";")] for plan in right.split("||")]})
    return out


def fits(step: str, wanted: str) -> bool:
    kind, _, rest = wanted.partition(" ")
    got, _, answer = step.partition(" ")
    if got != kind:
        return False
    clean = lambda t: " ".join(re.sub(r"[^\w+]+", " ", t.lower().replace("ß", "ss")).split())
    a, w = clean(answer), clean(rest)
    if kind in ("press", "timer", "chess", "volume", "scroll"):
        return a == w or (kind == "press" and a.replace("return", "enter") == w) or (kind == "timer" and a.startswith(w.split()[0] + " ") and all(x in a for x in w.split()))
    return all(x in a for x in w.split())


def timer(step: str) -> str:
    """The model copies the duration; exact code turns it into seconds."""
    if not step.startswith("timer "):
        return step
    length, _, about = step[6:].partition(": ")
    return f"timer {seconds(length):.0f} {about}".strip()


def right(plan: str, accept: list[list[str]]) -> bool:
    steps = [timer(s.strip()) for s in plan.strip().split("\n") if s.strip()]
    return any(len(steps) == len(a) and all(map(fits, steps, a)) for a in accept)


def report(plans: list[str], items: list[dict], show: bool = True) -> float:
    ok = [right(p, i["accept"]) for p, i in zip(plans, items)]
    if show:
        for good, p, i in zip(ok, plans, items):
            if not good:
                print(f"  BAD {i['front']:9} {i['said']!r} -> {p!r}   wanted {' || '.join('; '.join(a) for a in i['accept'])}")
    print(f"EXAM {sum(ok)}/{len(ok)} = {100 * sum(ok) / len(ok):.1f}%")
    return sum(ok) / len(ok)
