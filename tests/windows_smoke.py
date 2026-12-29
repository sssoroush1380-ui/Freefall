"""Drives a real Windows desktop. Run by CI: python tests/windows_smoke.py desktop | speech | TASK MODEL"""
import io
import sys
import threading
import time

import comtypes.client
import numpy as np
from PIL import Image

from freefall.config import Config
from freefall.takeover import Takeover
from freefall.windows import WindowsDesktop


def wait_for(check, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if value := check():
            return value
        time.sleep(0.3)
    raise AssertionError("timed out")


def document_text(d):
    """Read the editor back through UI Automation, independently of what we think we typed."""
    U = d._U
    root = d._uia.ElementFromHandle(d.context().window)
    for kind in (50030, 50004):
        e = root.FindFirst(U.TreeScope_Descendants, d._uia.CreatePropertyCondition(30003, kind))
        if e:
            for pid, iface, get in ((10014, U.IUIAutomationTextPattern, lambda p: p.DocumentRange.GetText(-1)),
                                    (10002, U.IUIAutomationValuePattern, lambda p: p.CurrentValue)):
                p = e.GetCurrentPattern(pid)
                if p:
                    return get(p.QueryInterface(iface))
    return ""


def is_notepad(d):
    return "notepad" in d.context().process.lower()


def desktop():
    d = WindowsDesktop()
    user = threading.Event()
    t = Takeover(user.set)
    t.start()
    time.sleep(0.5)
    print("start menu:", len(d._start_menu()), "apps; launched:", d.open_app("notepad"))
    wait_for(lambda: is_notepad(d))
    time.sleep(1)
    start = time.perf_counter()
    obs = d.observe()
    print(f"observe took {(time.perf_counter() - start) * 1000:.0f} ms\n{obs.describe()}")
    assert obs.elements
    edit = next(e for e in obs.elements if e.role in ("Edit", "Document"))
    d.click(*edit.center)
    d.type_text("Hello wörld سلام 🙂\nsecond line")
    time.sleep(0.5)
    text = document_text(d)
    print("read back:", ascii(text))
    assert "Hello wörld سلام 🙂" in text and "second line" in text
    seen = next(e for e in d.observe().elements if e.role in ("Edit", "Document")).value
    assert seen == "Hello wörld سلام 🙂\nsecond line", ascii(seen)
    d.press(["ctrl", "a"])
    d.press(["delete"])
    time.sleep(0.3)
    assert "Hello" not in document_text(d)
    shot = Image.open(io.BytesIO(d.screenshot(obs.screen)))
    print("screenshot", shot.size)
    assert max(shot.size) <= 1280
    assert not user.is_set(), "the agent's own input was mistaken for the user's"
    t.stop()


def synth(text):
    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    stream = comtypes.client.CreateObject("SAPI.SpMemoryStream")
    stream.Format.Type = 18  # 16 kHz, 16 bit, mono
    voice.AudioOutputStream = stream
    voice.Speak(text)
    return np.frombuffer(bytes(stream.GetData()), np.int16).astype(np.float32) / 32768


def listening(d, session):
    """The app's own engine as the judge between the two listening models."""
    from freefall.engine import USUAL_WORDS, Engine
    from freefall.settings import Settings
    from freefall.voice import Transcriber, TwoEars
    engine = Engine(Settings(), lambda *a, **k: None, None)
    engine._desktop, engine.session = d, session
    engine._load_planner()
    d.load_apps()
    voice = Settings().config().voice
    Transcriber(voice, download=True)
    stt = Transcriber(voice, judge=engine.judge)
    assert isinstance(stt, TwoEars), "the second model is missing"
    stt.hint = USUAL_WORDS[""]
    return engine, stt


def live():
    """An open microphone, no keys: noise and phantom words do nothing, spoken commands are carried out."""
    from freefall.agent import Agent
    from freefall.session import Session
    from freefall.settings import Settings
    from freefall.voice import BLOCK, RATE, Listener
    cfg = Settings().config()
    assert cfg.voice.input == "open" and cfg.voice.wake_word == ""
    session, states, d = Session(), [], WindowsDesktop()
    _, stt = listening(d, session)
    ear = Listener(cfg.voice, stt, session.hear, lambda: session.expecting, lambda: False, print,
                   on_state=states.append)
    ear.start_worker()
    rng = np.random.default_rng(1)

    def room(audio):
        audio = np.concatenate([audio, np.zeros(int(RATE * 1.5), np.float32)])
        audio = audio + rng.normal(0, 0.002, len(audio)).astype(np.float32)
        for i in range(0, len(audio) - BLOCK, BLOCK):
            ear._block(audio[i:i + BLOCK, None], BLOCK, None, None)
            time.sleep(BLOCK / RATE / 4)

    knock = np.zeros(RATE, np.float32)
    knock[4000:9000] = rng.normal(0, 0.2, 5000)
    room(np.zeros(RATE, np.float32))
    room(knock)
    room(synth("Thank you."))
    time.sleep(8)
    assert session.tasks.empty(), session.tasks.get()
    agent = Agent(cfg, d, None, session, lambda s: print(">", s), print)
    for words, app in (("Open Notepad.", "notepad"), ("Open Calculator.", "calc")):
        start = time.time()
        room(synth(words))
        said = session.tasks.get(timeout=40)
        agent.run(said)
        wait_for(lambda: app in d.context().process.lower())
        print(f"spoke {words!r}, heard {said!r}, app in front after {time.time() - start:.1f}s")
    ear.tap()  # paused: nothing gets through
    room(synth("Open Notepad."))
    time.sleep(6)
    assert session.tasks.empty() and states[-1] == "muted", states


def board():
    """Spoken chess moves on Lichess's own board in a real browser, on a board that needs dragging, and a game with a bot."""
    import functools
    import http.server
    import subprocess
    from pathlib import Path
    from freefall import chess
    from freefall.agent import Agent
    from freefall.session import Session
    from freefall.settings import Settings
    from freefall.engine import CHESS_WORDS
    cfg = Settings().config()
    here = Path(__file__).parent
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(here))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    d, session, memory = WindowsDesktop(), Session(), chess.Memory()
    engine, stt = listening(d, session)
    engine._chess_seen, stt.hint = time.monotonic(), CHESS_WORDS
    agent = Agent(cfg, d, None, session, lambda s: (print(">", s), "computer?" in s and session.hear("yes")), print, memory=memory)
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    slow = []

    def show(page):
        subprocess.Popen([edge, "--no-first-run", f"--user-data-dir={Path.home() / 'edge-test'}", "--window-size=820,700",
                          "--window-position=20,10", f"--app=http://127.0.0.1:{server.server_port}/{page}"])
        wait_for(lambda: "ready" in d.context().title, 40)
        time.sleep(1.5)

    for page in ("lichess.html", "board.html?drag"):
        show(page)
        for words in ("Pawn to e4.", "Knight to f3.", "Bishop to c4.", "Castle kingside.", "d2 to d4.", "Knight to c3."):
            start = time.perf_counter()
            said = stt.transcribe(synth(words))
            heard = time.perf_counter()
            result = agent.run(said)
            print(f"said {words!r}, heard {said!r} in {heard - start:.2f}s -> {result!r} in {time.perf_counter() - heard:.2f}s")
            slow.append(heard - start)
        title = d.context().title
        print(title)
        assert "e2e4 g1f3 f1c4 e1g1 d2d4 b1c3" in title, title
    show("lichess.html?bot")
    for i in range(4):
        print(agent.run("make a move"))
        time.sleep(1.2)
    print(d.context().title)
    assert len(d.context().title.replace("Chess ", "").split()[:4]) == 4


EVERYDAY = [  # what is said, and what must be in the plan
    ("I'd like to watch something about black holes on youtube", ("search", "black holes")),
    ("find me a good recipe for lentil soup", ("search", "lentil")),
    ("what's the capital of Australia", ("say", "canberra")),
    ("make the selected text italic", ("press", "ctrl+i")),
    ("write a letter to my landlord in word about the broken heater", ("type", "dear")),
    ("I need to do some statistics, open SPSS for me", ("open", "spss")),
    ("look for papers about vitamin D and depression", ("search", "vitamin d")),
    ("check if I have any new emails", ("", "")),
    ("start a new game against the computer", ("screen", "")),
    ("no I told her we would come on Friday", ("ignore", "")),
    ("how do I get to the central station in Vienna", ("search", "station")),
    ("open excel and make a table of my monthly expenses", ("screen", "")),
    ("undo the last thing I did", ("press", "ctrl+z")),
    ("go to the chess website and start a game with a bot", ("web", "chess")),
]


def plans(model):
    """How well and how fast the offline model turns everyday speech into steps."""
    from freefall import instant
    from freefall.agent import SYSTEM
    from freefall.actions import PLAN, objects
    from freefall.llm import Model
    cfg = Config()
    cfg.model.name = model
    brain, right, times = Model(cfg), 0, []
    start = time.perf_counter()
    brain.warm_up(SYSTEM)
    print(f"warm-up {time.perf_counter() - start:.0f}s")
    for said, (do, what) in EVERYDAY:
        start, steps, first = time.perf_counter(), [], None
        prompt = f"PLAN\nFront window: Document1 - Word (WINWORD.EXE)\nThe user said: {said}"
        try:
            for step in objects(brain.stream(SYSTEM, prompt, None, threading.Event(), schema=PLAN), "steps"):
                first = first or time.perf_counter() - start
                step = instant.review(step, said, "Document1 - Word WINWORD.EXE", steps)
                if step:
                    steps.append(step)
        except ValueError as e:
            steps = [{"do": f"error {e}", "what": ""}]
        if not steps or instant.unfinished(said, steps):
            steps.append({"do": "screen", "what": "(the rest)"})
        ok = any(do in s["do"] and what in s["what"].lower() for s in steps)
        right += ok
        times.append(first or 99)
        print(f"{'ok ' if ok else 'BAD'} {first or 99:4.1f}s {time.perf_counter() - start:4.1f}s {said!r} -> "
              + "; ".join(f"{s['do']}: {s['what']}" for s in steps))
    print(f"PLANS {right}/{len(EVERYDAY)} right, first step after {sorted(times)[len(times) // 2]:.1f}s (median)")
    assert right >= len(EVERYDAY) - 3


def instant():
    """Commands without the AI model, on real windows."""
    from freefall.agent import Agent
    from freefall.instant import Shared
    from freefall.session import Session
    from freefall.settings import Settings
    d, shared, session = WindowsDesktop(), Shared(), Session()
    start = time.perf_counter()
    d.load_apps()
    print(f"listing the apps took {time.perf_counter() - start:.1f}s, now done in advance")

    class Reader:
        def stream(self, system, user, image, cancel, schema=None):
            assert not schema, f"needed the AI for: {user}"
            self.seen = user
            yield "Zweite Zeile."
    reader = Reader()

    def say(text):
        start = time.perf_counter()
        result = Agent(Settings().config(), d, reader, session, lambda s: None, shared=shared).run(text)
        print(f"{text!r} -> {result!r} in {time.perf_counter() - start:.2f}s, front: {d.context().process}")
        return result

    front = lambda name: name in d.context().process.lower()
    say("Open Notepad.")
    assert front("notepad")
    for text in ("start dictation", "The first sentence.", "A mistake.", "Scratch that.", "New line.", "The second line.",
                 "Stop dictation."):
        say(text)
    text = document_text(d)
    print("read back:", ascii(text))
    assert text.replace("\r\n", "\n") == "The first sentence. \nThe second line. "
    d._set_clipboard("keep me")
    say("select all")
    assert say("translate this to German") == "Zweite Zeile." and "The second line." in reader.seen
    assert d._clipboard() == "keep me"
    say("insert it")
    assert document_text(d) == "Zweite Zeile."
    say("maximize")
    time.sleep(0.5)
    assert say("click Format") == "Done."
    time.sleep(0.5)
    d.press(["esc"]); d.press(["esc"])
    say("show numbers")
    assert shared.numbers
    say("number " + str(next(i for i, e in enumerate(shared.numbers, 1) if e.role in ("Edit", "Document"))))
    say("type  Ende")
    assert "Ende" in document_text(d)
    say("Open Calculator.")
    assert front("calc")
    say("switch to note pad")
    assert front("notepad")
    say("minimize")
    time.sleep(0.5)
    assert not front("notepad")
    say("switch to Notepad")
    assert front("notepad")
    say("volume up")
    say("Open Calculator, no wait, Notepad.")
    assert front("notepad")
    say("open Calculator and switch to Notepad")
    assert front("notepad")
    say("Open Chrome and go to example.com.")
    wait_for(lambda: front("chrome"), 30)
    wait_for(lambda: "example" in d.context().title.lower() or "chrome" in d.context().title.lower(), 20)
    print("browser:", d.context().title)


def speech():
    """The speech engines on the same sentences: what they hear and how long they take."""
    from freefall.config import VoiceConfig
    from freefall.voice import RATE, Transcriber
    lines = ["Open Notepad and write hello world.", "Open the Chrome and go to chess.com.", "Knight to f3.", "Stop.", "Yes.",
             "Queen takes d5.", "Search PubMed for vitamin D and depression.", "Show numbers.", "Twenty three."]
    for name in ("parakeet", "small"):
        start = time.perf_counter()
        Transcriber(VoiceConfig(whisper=name), download=True)
        stt = Transcriber(VoiceConfig(whisper=name))  # again, from local files only
        print(f"{name}: ready after {time.perf_counter() - start:.0f}s")
        for line in lines if name == "parakeet" else lines[:3]:
            audio = synth(line)
            start = time.perf_counter()
            text = stt.transcribe(audio)
            print(f"{name:9} {len(audio) / RATE:.1f}s of speech in {time.perf_counter() - start:.2f}s: {line!r} -> {text!r}")
            if line == lines[0]:
                assert "notepad" in text.lower().replace(" ", "") and "hello world" in text.lower()
        if name == "parakeet":
            from freefall.engine import CHESS_WORDS, USUAL_WORDS
            from freefall.tinyasr import TinyEars
            second = TinyEars("en")
            for line in lines:
                second.hint = CHESS_WORDS if "f3" in line or "d5" in line else USUAL_WORDS[""]
                audio = synth(line)
                start = time.perf_counter()
                text = second.transcribe(audio)
                print(f"small tinyasr {len(audio) / RATE:.1f}s of speech in {time.perf_counter() - start:.2f}s: {line!r} -> {text!r}")
                if line == lines[0]:
                    assert "notepad" in text.lower().replace(" ", "") and "hello world" in text.lower()
            assert TinyEars("fa").transcribe(np.zeros(RATE, np.float32)) == ""
            rng = np.random.default_rng(0)
            for what, noise in (("silence", np.zeros(RATE)), ("hiss", rng.normal(0, 0.05, RATE)), ("hum", 0.2 * np.sin(np.arange(RATE) / 20))):
                print(f"{what}: {stt.transcribe(noise.astype(np.float32))!r}")


TASKS = {
    "write": ("Open Notepad and write hello world.",
              lambda text, result, screen: text.strip().lower().rstrip(".") == "hello world"),
    "list": ("Open Notepad and make a shopping list with milk, eggs and bread, one item per line.",
             lambda text, result, screen: [w for w in ("milk", "eggs", "bread") if text.lower().count(w) != 1] == []
             and len(text.strip().splitlines()) in (3, 4)),
    "calculate": ("Use the Calculator app to work out 12 times 34 and tell me the result.",
                  lambda text, result, screen: "408" in result and "408" in screen.texts),
}


def agent(name, model):
    from freefall.agent import SYSTEM, Agent
    from freefall.llm import Model
    from freefall.session import Session
    task, check = TASKS[name.removesuffix("-again")]
    cfg = Config()
    cfg.model.name, cfg.model.timeout, cfg.agent.max_steps = model, 600, 12
    d = WindowsDesktop()
    print("task:", task)
    brain = Model(cfg)
    start = time.perf_counter()
    brain.warm_up(SYSTEM)  # the app does this while it starts
    print(f"warm-up {time.perf_counter() - start:.0f}s")
    start = time.perf_counter()
    result = Agent(cfg, d, brain, Session(), lambda s: print(">", s), print).run(task)
    print(f"TOTAL {time.perf_counter() - start:.0f}s")
    screen = d.observe()
    print("final state:", screen.describe(), sep="\n")
    text = document_text(d) if is_notepad(d) else ""
    print("result:", result, "\nread back:", ascii(text))
    assert check(text, result, screen), "the task was not done correctly"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    what = sys.argv[1]
    if what == "desktop":
        desktop()
    elif what == "speech":
        speech()
    elif what in ("live", "board", "instant"):
        globals()[what]()
    elif what == "plans":
        plans(sys.argv[2])
    else:
        agent(what, sys.argv[2])
    print("ALL OK")
