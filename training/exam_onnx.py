"""The exam with the packaged model, as Freefall runs it: python training/exam_onnx.py FOLDER [EXAM]"""
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import exam  # noqa: E402

from freefall.planner import Planner  # noqa: E402

p = Planner(Path(sys.argv[1]))
items = exam.load(*sys.argv[2:3])
start, plans, sure = time.time(), [], []
for i in items:
    steps, s = p.plan(i["front"], i["title"], i["said"])
    plans.append("\n".join(steps))
    sure.append(s)
print(f"{1000 * (time.time() - start) / len(items):.0f} ms per request")
exam.report(plans, items, show="-v" in sys.argv)
ok = [exam.right(p, i["accept"]) for p, i in zip(plans, items)]
for limit in (0, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
    kept = [o for o, s in zip(ok, sure) if s >= limit]
    print(f"sure >= {limit:.2f}: answers {100 * len(kept) / len(ok):.0f}% of requests, {100 * sum(kept) / max(1, len(kept)):.1f}% right")
