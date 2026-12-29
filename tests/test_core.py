import http.server
import json
import threading
import time

import numpy as np
import pytest

from freefall.actions import Action, BadAction, parse
from freefall.agent import Agent
from freefall import instant
from freefall.config import Config, load
from freefall.desktop import Context, Element, Observation
from freefall.llm import Cancelled, Model
from freefall.safety import Policy
from freefall.session import Session, is_yes
from freefall.voice import BLOCK, Endpointer, strip_wake_word


class FakeDesktop:
    def __init__(self, elements=(), ctx=None):
        self.ctx = ctx or Context(1, "Untitled - Notepad", "notepad.exe")
        self.elements, self.did, self.on_act = list(elements), [], None

    def context(self): return Context(**vars(self.ctx))
    def observe(self): return Observation(self.context(), self.elements, screen=(0, 0, 1001, 501))
    def screenshot(self, screen): self.did.append("shot"); return b"jpeg"

    def _do(self, *what):
        self.did.append(what)
        if self.on_act:
            self.on_act(what)

    def click(self, x, y, button="left", count=1): self._do("click", x, y, button, count)
    def type_text(self, text): self._do("type", text)
    def press(self, keys): self._do("key", "+".join(keys))
    def scroll(self, amount): self._do("scroll", amount)
    def open_url(self, url, browser=""): self._do("url", url, browser)
    def open_app(self, name): self._do("open", name); return name if name != "nope" else None


class FakeModel:
    def __init__(self, *turns): self.turns, self.seen = list(turns), []

    plan = None  # by default the planner says: look at the screen

    def stream(self, system, user, image, cancel, schema=None):
        if user.startswith("PLAN"):
            self.planned = user
            yield json.dumps({"steps": self.plan or [{"do": "screen", "what": "do it"}]})
            return
        self.seen.append((user, image))
        yield json.dumps({"thought": "t", "actions": self.turns.pop(0)})


DONE = [{"type": "done", "text": "ok!"}]


def go(task, desktop, *turns, answers=()):
    cfg = Config()
    cfg.agent.settle = cfg.agent.open_wait = cfg.agent.patience = 0
    session, model, said = Session(), FakeModel(*turns), []
    replies = list(answers)

    def say(text):
        said.append(text)
        if text.startswith("Should I") and replies:
            session.hear(replies.pop(0))
    agent = Agent(cfg, desktop, model, session, say)
    return agent.run(task), model, said, session


BUTTONS = [Element(i, "Button", n, (i * 10, 0, i * 10 + 10, 10)) for i, n in enumerate(["Bold", "Send", "A", "B"], 1)]


def test_batch_runs_and_finishes():
    d = FakeDesktop(BUTTONS)
    result, model, *_ = go("make it bold", d, [{"type": "click", "id": 1}, {"type": "type", "text": "hi"}], DONE)
    assert result == "ok!" and d.did == [("click", 15, 5, "left", 1), ("type", "hi")]
    assert model.seen[0][1] is None  # enough elements: no screenshot


def test_screenshot_when_app_reports_little_or_model_looks():
    assert go("x y", FakeDesktop(), DONE)[1].seen[0][1] == b"jpeg"
    seen = go("x y", FakeDesktop(BUTTONS), [{"type": "look"}], DONE)[1].seen
    assert [s[1] for s in seen] == [None, b"jpeg"]


def test_risky_click_needs_yes():
    turn = [{"type": "click", "id": 2}]
    d = FakeDesktop(BUTTONS)
    go("mail bob", d, turn, DONE, answers=["Yes."])
    assert d.did == [("click", 25, 5, "left", 1)]
    for reply in ("no", "yes but not yet", "what?"):
        d = FakeDesktop(BUTTONS)
        go("mail bob", d, turn, DONE, answers=[reply])
        assert d.did == []


def test_risky_click_by_coordinates_is_caught_too():
    d = FakeDesktop(BUTTONS)
    go("mail bob", d, [{"type": "click", "x": 25, "y": 10, "target": "blue icon"}], DONE, answers=["no"])
    assert d.did == []


def test_window_change_aborts_rest_of_batch():
    d = FakeDesktop(BUTTONS)
    d.on_act = lambda what: setattr(d.ctx, "window", 2)
    go("x y", d, [{"type": "click", "id": 1}, {"type": "type", "text": "secret"}], DONE)
    assert len(d.did) == 1


def test_password_fields_are_refused():
    d = FakeDesktop([Element(1, "Edit", "Password", (0, 0, 9, 9), password=True), *BUTTONS[1:]])
    _, model, *_ = go("log in", d, [{"type": "type", "id": 1, "text": "x"}], DONE)
    assert d.did == [] and "refused" in model.seen[1][0]


def test_takeover_stops_long_typing():
    d = FakeDesktop(BUTTONS)
    cfg = Config(); cfg.agent.settle = 0
    s = Session()
    d.on_act = lambda what: s.takeover()
    result = Agent(cfg, d, FakeModel([{"type": "type", "text": "a" * 100}]), s, lambda t: None).run("write a lot")
    assert result == "Stopped, you took over." and d.did == [("type", "a" * 20)]


def test_added_instruction_reaches_model_and_stuck_loop_ends():
    d = FakeDesktop(BUTTONS)
    cfg = Config(); cfg.agent.settle = 0
    s = Session()
    d.on_act = lambda what: s.hear("use red")
    m = FakeModel(*[[{"type": "click", "id": 1}]] * 3)
    assert "stuck" in Agent(cfg, d, m, s, lambda t: None).run("x y")
    assert "unrelated talk): use red" in m.seen[1][0]


def test_bad_answers_are_fed_back():
    d = FakeDesktop(BUTTONS)
    result, model, *_ = go("x y", d, [{"type": "click"}], [{"type": "click", "id": 99}], DONE)
    assert result == "ok!" and d.did == []
    assert "rejected" in model.seen[1][0] and "no element [99]" in model.seen[2][0]


def test_quick_commands():
    C = instant.Command
    for said, meant in {
        "Open Notepad.": C("open", "notepad"), "Please scroll down": C("scroll", "down"), "press control s": C("key", "ctrl+s"),
        "Volume up": C("volume", "volumeup"), "turn it down": C("volume", "volumedown"), "maximize": C("key", "win+up"),
        "Switch to Word.": C("switch", "word"), "click File": C("click", "file", "click"), "press the OK button": C("click", "ok", "press"),
        "double click Data": C("click", "data", "double click"), "seven": None, "show numbers": C("numbers"),
        "Start dictation.": C("dictate"), "type Hello World": C("type", "Hello World"),
        "remind me in 20 minutes to Call Sara": C("timer", "1200.0", "Call Sara"), "set a timer for ten minutes": C("timer", "600", ""),
        "set a 5 minute timer": C("timer", "300.0", ""), "go to chess.com": C("url", "https://chess.com", "Opening chess.com"),
        "translate this to Persian": C("ask", "Translate the text into Persian. Answer with the translation only."),
        "When I say work mode, open Word and then open EndNote": C("learn", "work mode", "open Word and then open EndNote"),
        "forget the shortcut work mode": C("forget", "work mode"), "öffne Word": C("open", "word"), "کروم رو باز کن": C("open", "کروم"),
    }.items():
        assert instant.parse(said) == meant, said
    url = lambda t: instant.parse(t).arg
    assert url("Search PubMed for GLP-1 and heart failure") == "https://pubmed.ncbi.nlm.nih.gov/?term=GLP-1+and+heart+failure"
    assert url("search for lofi music on YouTube").startswith("https://www.youtube.com/results?search_query=lofi+music")
    for t in ("open a new file in Word", "press the blue button on the left", "write an email to Bob", "click it",
              "explain quantum physics", "make this paragraph bold", "find the total in the table"):
        assert instant.parse(t) is None, t


def test_commands_can_be_chained():
    d = FakeDesktop(BUTTONS)
    result, model, *_ = go("Open Chrome and maximize, then scroll down", d)
    assert result == "Done." and model.seen == []
    assert d.did == [("open", "chrome"), ("key", "win+up"), ("scroll", -5), ("scroll", -5)]
    assert instant.split("type milk and eggs") == (instant.Command("type", "milk and eggs"), "")
    assert go("open nope", FakeDesktop(), DONE)[0] == "ok!"  # falls through to the model


def test_click_by_name_needs_no_model_but_still_asks_before_sending():
    d = FakeDesktop(BUTTONS)
    result, model, *_ = go("click bold", d)
    assert result == "Done." and d.did == [("click", 15, 5, "left", 1)] and model.seen == []
    d = FakeDesktop(BUTTONS)
    assert go("click send", d, answers=["no"])[0] == "Okay, I left it." and d.did == []


def test_match_is_forgiving_but_not_reckless():
    named = lambda *names: [Element(i, "Button", n, (i * 20, 0, i * 20 + 9, 9)) for i, n in enumerate(names)]
    assert instant.match("save as", named("Save", "Save As...", "Share")).name == "Save As..."
    assert instant.match("end note", named("EndNote", "Notes")).name == "EndNote"
    assert instant.match("cancle", named("Cancel", "OK")).name == "Cancel"
    assert instant.match("delete", named("Delete row", "Delete column")) is None


def chat(desktop, *said, model=None, shared=None):
    """Several commands in a row, each with a new Agent, as in the app."""
    shared, out, s = shared or instant.Shared(), [], Session()
    cfg = Config()
    cfg.agent.settle = cfg.agent.open_wait = cfg.agent.patience = 0
    for text in said:
        out.append(Agent(cfg, desktop, model or FakeModel(), s, lambda t: None, shared=shared).run(text))
    return out, shared, s


def test_show_numbers_then_say_one():
    d = FakeDesktop(BUTTONS)
    out, shared, s = chat(d, "show numbers", "Three.")
    assert d.did == [("click", 35, 5, "left", 1)] and shared.numbers == [] and not s.expecting
    assert instant.number("number twenty three") == 23 and instant.number("click 7") == 7 and instant.number("seven people") is None
    d = FakeDesktop(BUTTONS)
    chat(d, "show numbers", "scroll down")  # any other command works too and hides them
    assert d.did == [("scroll", -5), ("scroll", -5)]


def test_dictation():
    d = Typing()
    out, shared, s = chat(d, "start dictation", "The study was small.", "Open Notepad.", "scratch that", "New paragraph.", "Thank you.")
    assert "".join(x[1] for x in d.did if x[0] == "type") == "The study was small. Open Notepad. Thank you. "
    assert sum(x == ("key", "backspace") for x in d.did) == len("Open Notepad. ") and ("key", "enter") in d.did
    assert s.expecting  # short words count while dictating
    chat(d, "stop dictation", shared=shared)
    assert not shared.dictating
    assert instant.dictated("It ended. New paragraph. We then began.") == ("text", "It ended.\n\nWe then began. ")


def test_dictation_stays_out_of_passwords_and_terminals_and_does_not_send():
    d = FakeDesktop(ctx=Context(1, "Login", "chrome.exe", focused_password=True))
    chat(d, "start dictation", "my secret")
    d2 = FakeDesktop(ctx=Context(1, "PowerShell", "WindowsTerminal.exe"))
    chat(d2, "start dictation", "remove everything")
    assert d.did == d2.did == []
    d3 = FakeDesktop(ctx=Context(1, "#general - Slack", "slack.exe"))
    chat(d3, "start dictation", "Hi", "new line")
    assert ("key", "shift+enter") in d3.did and ("key", "enter") not in d3.did


def test_shortcuts_are_kept(tmp_path):
    file, d = tmp_path / "shortcuts.json", FakeDesktop(BUTTONS)
    chat(d, "When I say work mode, open Word and open Endnote", shared=instant.Shared(file))
    chat(d, "Work mode.", shared=instant.Shared(file))
    assert d.did == [("open", "word"), ("open", "endnote")]


def test_translate_selection_and_insert():
    class Reader:
        def stream(self, system, user, image, cancel, schema=None):
            assert schema is None and "Guten Tag" in user and "Persian" in user
            yield from ("روز ", "بخیر")
    d = Typing(); d.selected_text = lambda: "Guten Tag"
    out, *_ = chat(d, "translate this to Persian", "insert it", model=Reader())
    assert out[0] == "روز بخیر" and d.did == [("type", "روز بخیر")]
    d.selected_text = lambda: ""
    assert "Select some text" in chat(d, "explain this")[0][0]


def test_timer_and_clock_answer_without_the_model():
    events = []
    a = Agent(Config(), FakeDesktop(), FakeModel(), Session(), lambda t: None, emit=lambda k, **d: events.append((k, d)))
    assert a.run("remind me in 2 minutes to stretch").startswith("I'll remind you at")
    assert ("timer", {"seconds": 120.0, "text": "stretch"}) in events and a.run("what time is it").startswith("It's ")


@pytest.mark.parametrize("action,ctx,asks", [
    (Action("key", keys=("enter",)), Context(title="Untitled - Notepad", process="notepad.exe"), False),
    (Action("key", keys=("enter",)), Context(title="#general - Slack", process="slack.exe"), True),
    (Action("key", keys=("enter",)), Context(title="Inbox - Gmail - Google Chrome", process="chrome.exe"), True),
    (Action("key", keys=("enter",)), Context(title="x", process="x.exe", focused="Delete"), True),
    (Action("key", keys=("delete",)), Context(title="Documents", process="explorer.exe"), True),
    (Action("key", keys=("delete",)), Context(title="Untitled - Notepad", process="notepad.exe"), False),
    (Action("type", text="dir"), Context(title="PS", process="WindowsTerminal.exe"), True),
    (Action("open_app", text="Windows PowerShell"), Context(), True),
    (Action("open_app", text="spotify"), Context(), False),
    (Action("key", keys=("win", "r")), Context(), True),
])
def test_policy(action, ctx, asks):
    assert bool(Policy().needs_ok(action, ctx)) == asks


def test_policy_matches_whole_words_and_extra_words():
    click = Action("click", id=1)
    assert not Policy().needs_ok(click, Context(), "Postpone")
    assert Policy(["löschen"]).needs_ok(click, Context(), "Datei löschen")


def test_offline_mode_refuses_remote_servers(tmp_path):
    for url in ("https://api.example.com/v1", "http://192.168.1.5:11434", "http://127.0.0.1.evil.com"):
        f = tmp_path / "c.toml"
        f.write_text(f'[model]\nbase_url = "{url}"')
        with pytest.raises(ValueError, match="offline"):
            load(str(f))


def test_example_config_loads():
    assert load("config.example.toml") == Config()


def test_yes_is_strict():
    assert is_yes("Yes, please!") and is_yes("Go ahead.")
    assert not is_yes("yes, no wait") and not is_yes("I don't know")


def test_parse_rejects_junk():
    for bad in ("nope", '{"actions": []}', '{"actions": [{"type": "rm"}]}',
                '{"actions": [{"type": "key", "keys": "ctrl+banana"}]}'):
        with pytest.raises(BadAction):
            parse(bad)


def test_cancel_interrupts_a_slow_model():
    class Slow(http.server.BaseHTTPRequestHandler):
        def do_POST(self): time.sleep(3)
        def log_message(self, *a): pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cfg = Config()
    cfg.model.base_url = f"http://127.0.0.1:{server.server_port}"
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    start = time.monotonic()
    with pytest.raises(Cancelled):
        Model(cfg).ask("s", "u", None, cancel)
    assert time.monotonic() - start < 1


def test_endpointer_and_wake_word():
    rng, e, out = np.random.default_rng(0), Endpointer(), []
    for level, n in ((0.001, 50), (0.1, 40), (0.001, 40), (0.1, 40), (0.001, 40)):
        for _ in range(n):
            a = e.feed((rng.normal(0, level, BLOCK)).astype(np.float32))
            if a is not None:
                out.append(a)
    assert len(out) == 2 and all(1.2 * 16000 < len(a) < 2.6 * 16000 for a in out)
    assert strip_wake_word("Hey computer, open Notepad.", "computer") == "open Notepad."
    assert strip_wake_word("my computer is slow", "computer") is None


def test_field_contents_are_shown_to_the_model():
    d = FakeDesktop([Element(1, "Edit", "Body", (0, 0, 9, 9), value="hello\nworld"), *BUTTONS[1:]])
    assert r'[1] Edit "Body" contains "hello\nworld"' in go("x y", d, DONE)[1].seen[0][0]


def test_history_names_what_was_clicked_and_says_when_nothing_changed():
    prompt = go("x y", FakeDesktop(BUTTONS), [{"type": "click", "id": 1}], DONE)[1].seen[1][0]
    assert 'click [1] "Bold" -> ok' in prompt and "nothing visible changed" in prompt


def test_name_wins_when_id_and_name_disagree():
    d = FakeDesktop([Element(i, "Button", n, (i * 10, 0, i * 10 + 10, 10)) for i, n in enumerate("7418", 1)])
    _, model, *_ = go("x y", d, [{"type": "click", "target": "4", "id": 4}], DONE)
    assert d.did == [("click", 25, 5, "left", 1)] and 'click [2] "4"' in model.seen[1][0]
    d = FakeDesktop(BUTTONS)  # and the safety check judges the element really clicked
    go("x y", d, [{"type": "click", "target": "Send", "id": 1}], DONE, answers=["no"])
    assert d.did == []


def test_advice_matches_the_hardware():
    from freefall.doctor import PC, advise
    assert (advise(PC(vram=12, ram=32)).mode, advise(PC(vram=12, ram=32)).model) == ("offline", "qwen3-vl:8b-instruct")
    assert (advise(PC(vram=6, ram=16)).mode, advise(PC(vram=6, ram=16)).model) == ("offline", "qwen3-vl:4b-instruct")
    assert advise(PC(vram=0.1, ram=16)).mode == "online" and advise(PC(ram=4)).mode == "online"


def test_settings_roundtrip_and_config(tmp_path, monkeypatch):
    from freefall.settings import Settings, folder
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert Settings.load() == Settings()
    Settings(mode="online", provider="openrouter", online_model="m").save()
    cfg = Settings.load().config()
    assert cfg.mode == "online" and cfg.model.name == "m" and "openrouter.ai" in cfg.model.base_url
    (folder() / "settings.json").write_text('{"mode": 5, "speak": false}')
    assert Settings.load() == Settings(speak=False)


class Provider(http.server.BaseHTTPRequestHandler):
    """A stand-in for an online provider that streams, one piece every 0.15 s."""
    protocol_version = "HTTP/1.1"
    pieces, refuse, seen, connections = [], (), [], set()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append((self.path, self.headers["Authorization"], body))
        self.connections.add(self.client_address)
        if any(k in body for k in self.refuse):
            self.send_response(400); self.send_header("Content-Length", "3"); self.end_headers(); self.wfile.write(b"bad")
            return
        self.send_response(200); self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
        try:
            for p in [*self.pieces, None]:
                line = f"data: {json.dumps({'choices': [{'delta': {'content': p}}]})}\n\n" if p else "data: [DONE]\n\n"
                self.wfile.write(f"{len(line.encode()):x}\r\n{line}\r\n".encode()); self.wfile.flush()
                time.sleep(0.15)
            self.wfile.write(b"0\r\n\r\n")
        except OSError:
            pass

    def log_message(self, *a): pass


@pytest.fixture
def provider(monkeypatch):
    for name, value in (("pieces", ["h", "i"]), ("refuse", ()), ("seen", []), ("connections", set())):
        monkeypatch.setattr(Provider, name, value)
    monkeypatch.setattr(Model, "_variant", {})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cfg = Config(mode="online")
    cfg.model.base_url = f"http://127.0.0.1:{server.server_port}/v1"
    yield Model(cfg, "k")
    server.shutdown()


def test_online_request_carries_key_and_image_without_any_server_of_ours(provider):
    assert provider.ask("s", "u", b"x", threading.Event()) == "hi"
    path, auth, body = Provider.seen[0]
    assert path == "/v1/chat/completions" and auth == "Bearer k" and body["reasoning_effort"] == "low"
    assert body["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_connection_is_reused(provider):
    provider.prepare()
    for _ in range(3):
        assert provider.ask("s", "u", None, threading.Event()) == "hi"
        time.sleep(0.1)
    assert len(Provider.connections) == 1


def test_provider_that_refuses_extras_still_works(provider):
    Provider.refuse = ("response_format",)
    assert [provider.ask("s", "u", None, threading.Event()) for _ in range(2)] == ["hi", "hi"]
    assert ["response_format" in b for *_, b in Provider.seen] == [True, True, False, False]


def test_first_action_happens_before_the_answer_is_finished(provider):
    Provider.pieces = ['{"thought": "t", "actions": [{"type": "click", "id": 1}', ', {"type": "cli', 'ck", "id": 3}', *" " * 12, "]}"]
    d, cfg = FakeDesktop(BUTTONS), Config()
    cfg.agent.settle, cfg.agent.max_steps = 0, 1
    times, start = [], time.monotonic()
    d.on_act = lambda what: times.append(time.monotonic() - start)
    agent = Agent(cfg, d, provider, Session(), lambda t: None)
    agent._plan = lambda *a: ""
    agent.run("x y")
    total = time.monotonic() - start
    assert len(d.did) == 2 and times[0] < 0.6 and times[1] < 1 and total > 1.5


def test_show_points_without_clicking_and_events_reach_the_ui(monkeypatch):
    d, events = FakeDesktop(BUTTONS), []
    cfg = Config(); cfg.agent.settle = 0
    s = Session()
    a = Agent(cfg, d, FakeModel([{"type": "show", "target": "Bold", "id": 1, "text": "Here"}], DONE), s,
              lambda t: None, emit=lambda kind, **k: events.append((kind, k)))
    monkeypatch.setattr(a, "_sleep", lambda t: None)
    a.run("where is bold")
    acting = next(k for kind, k in events if kind == "acting")
    assert d.did == [] and acting["text"] == "Here" and acting["rect"] == (10, 0, 20, 10)


def test_stop_and_yes_in_german_and_persian():
    from freefall.session import is_stop
    assert all(map(is_stop, ("Stopp!", "توقف", "Abbrechen."))) and is_yes("Ja, bitte.") and is_yes("بله")
    assert Policy().needs_ok(Action("click", id=1), Context(), "E-Mail senden")


def test_uses_the_model_that_is_already_installed(tmp_path, monkeypatch):
    from freefall import doctor
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path))
    for name in ("library/offline-assistant/latest", "library/gemma4/e4b", "library/nomic-embed-text/latest"):
        f = tmp_path / "manifests/registry.ollama.ai" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("{}")
    models = doctor.installed_models()
    assert models[0] == "gemma4:e4b" and "offline-assistant:latest" in models
    advice = doctor.advise(doctor.PC(ram=16, vram=0.5, models=models))
    assert advice.mode == "online" and advice.model == "gemma4:e4b"


def test_system_proxy_is_used_online_but_never_for_this_pc(monkeypatch):
    from urllib.parse import urlparse
    from freefall import llm
    monkeypatch.setattr(llm.urllib.request, "getproxies", lambda: {"https": "http://127.0.0.1:12334"})
    monkeypatch.setattr(llm.urllib.request, "proxy_bypass", lambda h: False)
    assert llm.system_proxy(urlparse("https://openrouter.ai/api/v1")) == ("127.0.0.1", 12334)
    assert llm.system_proxy(urlparse("http://127.0.0.1:11434")) is None
    monkeypatch.setattr(llm.urllib.request, "getproxies", dict)
    assert llm.system_proxy(urlparse("https://openrouter.ai/api/v1")) is None


def test_schema_and_parser_agree():
    from freefall.actions import SCHEMA, TYPES
    forms = SCHEMA["properties"]["actions"]["items"]["anyOf"]
    sample = {"target": "Bold", "id": 1, "x": 5, "y": 5, "x2": 9, "y2": 9, "text": "hi", "keys": "ctrl+s", "direction": "up"}
    seen = set()
    for form in forms:
        for kind in form["properties"]["type"]["enum"]:
            seen.add(kind)
            parse(json.dumps({"actions": [{"type": kind, **{k: sample[k] for k in form["required"][1:]}}]}))
    assert seen == set(TYPES)


def test_click_by_name_alone():
    d = FakeDesktop(BUTTONS)
    go("x y", d, [{"type": "click", "target": "bold"}], DONE)
    assert d.did == [("click", 15, 5, "left", 1)]
    d = FakeDesktop(BUTTONS)
    go("x y", d, [{"type": "click", "target": "Send"}], DONE, answers=["no"])
    assert d.did == []


def test_open_microphone_needs_no_wake_word_and_drops_phantoms():
    from freefall.voice import is_phantom
    assert strip_wake_word("open Notepad", "") == "open Notepad"
    assert is_phantom("Thank you.") and is_phantom("...") and not is_phantom("open notepad")


def test_talk_that_is_not_for_us_is_ignored_silently():
    result, _, said, _ = go("did you see the match yesterday", FakeDesktop(BUTTONS), [{"type": "ignore"}])
    assert result == "" and said == []


class Typing(FakeDesktop):
    """A field whose contents really change."""
    def __init__(self):
        super().__init__([Element(1, "Edit", "Body", (0, 0, 9, 9), value=""), *BUTTONS[1:]])
        self.broken = False

    def type_text(self, text):
        super().type_text(text)
        if not self.broken:
            self.elements[0] = Element(1, "Edit", "Body", (0, 0, 9, 9), value=self.elements[0].value + text)


def test_done_in_the_same_turn_saves_a_round_but_is_checked():
    turn = [{"type": "type", "text": "hello"}, {"type": "done", "text": "Written."}]
    result, model, *_ = go("write hello please", Typing(), turn)
    assert result == "Written." and len(model.seen) == 1
    d = Typing(); d.broken = True
    result, model, *_ = go("write hello please", d, turn, [{"type": "done", "text": "It failed."}])
    assert result == "It failed." and "check in the current window" in model.seen[1][0]


def test_invented_numbers_are_not_accepted():
    turn = [{"type": "type", "text": "12*34"}, {"type": "done", "text": "It is 408."}]
    _, model, *_ = go("work out 12 times 34", Typing(), turn, DONE)
    assert len(model.seen) == 2


def test_open_and_then_starts_without_the_model():
    d = FakeDesktop(BUTTONS)
    _, model, *_ = go("Open Notepad and write hello.", d, DONE)
    assert d.did == [("open", "notepad")] and "open notepad -> ok" in model.seen[0][0]


def test_recognition_starts_during_the_pause():
    from freefall.config import VoiceConfig
    from freefall.voice import Listener
    calls, heard = [], []

    class Slow:
        hint = None
        def transcribe(self, audio, vad=True):
            calls.append(time.monotonic()); time.sleep(0.3); return f"heard {round(len(audio) / 16000, 1)}"
    ear = Listener(VoiceConfig(input="open", wake_word=""), Slow(), lambda t: heard.append((time.monotonic(), t)),
                   lambda: False, lambda: False, lambda t: None)
    ear.start_worker()
    rng, ends = np.random.default_rng(0), []
    for level, n in ((0.001, 20), (0.1, 30), (0.001, 15), (0.1, 30), (0.001, 40)):  # a short pause in the middle
        for _ in range(n):
            ear._block(rng.normal(0, level, (BLOCK, 1)).astype(np.float32), BLOCK, None, None)
            time.sleep(0.01)
        ends.append(time.monotonic())
    time.sleep(0.6)
    assert len(heard) == 1 and len(calls) == 2  # the first attempt was thrown away
    assert heard[0][1].startswith("heard 2.")  # both halves


def test_language_is_detected_once_and_again_when_in_doubt():
    from types import SimpleNamespace as N
    from freefall.voice import Whisper
    t, asked, sure = Whisper.__new__(Whisper), [], [-0.2]
    t.language = t._detected = t.hint = None
    t._lock = threading.Lock()

    class Fake:
        def transcribe(self, audio, language=None, **k):
            asked.append(language)
            lp = sure[0] if language else -0.2
            return iter([N(text="hi", no_speech_prob=0, avg_logprob=lp)]), N(language=language or "en", language_probability=0.99)
    t._model = Fake()
    t.transcribe(None); t.transcribe(None)
    assert asked == [None, "en"]
    sure[0] = -0.9
    t.transcribe(None)
    assert asked == [None, "en", "en", None]


def test_never_closes_a_window_unasked():
    turn = [{"type": "key", "keys": "alt+f4"}]
    d = FakeDesktop(BUTTONS)
    _, model, *_ = go("write hello please", d, turn, DONE)
    assert d.did == [] and "did not ask to close" in model.seen[1][0]
    d = FakeDesktop(BUTTONS)
    go("close the browser please", d, turn, DONE)
    assert d.did == [("key", "alt+f4")]


def test_a_number_that_is_not_on_screen_is_questioned_once():
    claim = [{"type": "done", "text": "It is 408."}]
    result, model, *_ = go("work out 12 times 34", FakeDesktop(BUTTONS), claim, claim)
    assert result == "It is 408." and "not in the window" in model.seen[1][0]
    d = FakeDesktop([*BUTTONS, Element(9, "Text", "Display is 1,408", (0, 0, 9, 9))])
    assert len(go("work it out", d, [{"type": "done", "text": "It is 1408."}])[1].seen) == 1


def test_typing_never_presses_a_button_first():
    d = FakeDesktop([Element(1, "Edit", "Body", (0, 0, 10, 10)), Element(2, "Button", "2", (20, 0, 30, 10)), *BUTTONS[2:]])
    go("work it out", d, [{"type": "type", "id": 2, "text": "12"}, {"type": "type", "id": 1, "text": "x"}], DONE)
    assert d.did == [("type", "12"), ("click", 5, 5, "left", 1), ("type", "x")]


def test_format_menu_is_harmless_but_formatting_a_disk_is_not():
    click = Action("click", id=1)
    assert not Policy().needs_ok(click, Context(process="notepad.exe"), "Format")
    assert Policy().needs_ok(click, Context(process="explorer.exe"), "Format...")


def planned(task, *steps, desktop=None, turns=(), **k):
    d, m = desktop or FakeDesktop(BUTTONS), FakeModel(*turns)
    m.plan = list(steps)
    shared = k.pop("shared", None) or instant.Shared()
    out, *_ = chat(d, task, model=m, shared=shared)
    return out[0], d.did, m


def test_open_chrome_and_go_to_a_site_uses_chrome():
    for said in ("Open the Chrome and go to chess.com", "can you please open chrome, then go to chest dot com?", "go to chess.com in Chrome"):
        out, did, model = planned(said)
        assert did == [("url", "https://chess.com", "chrome")] and out == "Done." and model.seen == [], said
    d, shared = FakeDesktop(BUTTONS), instant.Shared()  # said in two breaths
    chat(d, "Open Chrome.", "And go to chess.com.", shared=shared)
    assert d.did == [("open", "chrome"), ("url", "https://chess.com", "chrome")]


def test_free_speech_becomes_instant_steps():
    out, did, model = planned("put on something relaxing", {"do": "search", "what": "youtube: relaxing music"})
    assert out == "Done." and did[0][1].endswith("search_query=relaxing+music") and model.seen == []
    out, did, model = planned("make it stand out and press the first one", {"do": "press", "what": "ctrl+b"}, {"do": "click", "what": "A"},
                              {"do": "screen", "what": "check the title"}, turns=[DONE])
    assert did == [("key", "ctrl+b"), ("click", 35, 5, "left", 1)]
    assert "still to do: check the title" in model.seen[0][0] and "press ctrl+b -> ok" in model.seen[0][0]
    assert planned("how many bones", {"do": "say", "what": "27"})[0] == "27"
    assert planned("he said that", {"do": "ignore", "what": ""})[0] == ""
    out, did, model = planned("press the thing", {"do": "click", "what": "Nowhere"}, turns=[DONE], desktop=FakeDesktop(BUTTONS))
    assert "click Nowhere -> not possible" in model.seen[0][0]


def test_planned_steps_obey_the_same_safety_rules(monkeypatch):
    monkeypatch.setattr(Session, "answer", lambda self, timeout=60: None)
    assert planned("get rid of it", {"do": "click", "what": "Send"})[1] == []


def test_politeness_is_ignored():
    for said in ("Could you please scroll down?", "okay, so I want you to scroll down please", "Hey, just scroll down for me"):
        assert instant.parse(said) == instant.Command("scroll", "down"), said


def test_quit_sleep_and_report():
    events = []
    def run(text, answer=None):
        s = Session()
        a = Agent(Config(), FakeDesktop(), FakeModel(), s, lambda t: s.hear(answer) if answer else None, emit=lambda k, **d: events.append(k))
        return a.run(text)
    run("quit free fall"); run("stop listening"); run("report a problem")
    assert [e for e in events if e in ("quit", "sleep", "report")] == ["quit", "sleep", "report"]
    events.clear()
    run("goodbye", "no"); assert "quit" not in events
    run("goodbye", "yes"); assert "quit" in events


def test_long_lists_show_what_the_task_mentions_first():
    many = [Element(i, "Button", f"Tool {i}", (0, 0, 9, 9)) for i in range(1, 80)] + \
           [Element(80, "Document", "Page", (0, 0, 9, 9)), Element(81, "Link", "New game", (0, 0, 9, 9)), Element(82, "Link", "Puzzles", (0, 0, 9, 9))]
    text = Observation(Context(), many).describe(10, "start a new game")
    assert "[81]" in text and "[82]" in text and text.count("[") == 10 and "72 more" in text


def test_slips_of_a_small_model_are_corrected():
    fix = lambda do, what, task="", front="", before=(): instant.review({"do": do, "what": what}, task, front, list(before))
    assert fix("open", "web: chess website") == {"do": "web", "what": "chess website"} and fix("open", "web") is None
    assert fix("open", "youtube") == {"do": "web", "what": "youtube.com"}
    assert fix("search", "black holes", "watch black holes", before=[{"do": "web", "what": "youtube.com"}])["what"] == "youtube: black holes"
    assert fix("search", "google: chess website") == {"do": "web", "what": "chess.com"}
    assert fix("search", "google: how to build a website")["do"] == "search"
    letter = "write a letter to my landlord about the broken heater"
    assert fix("type", letter, letter)["do"] == "screen"
    assert fix("say", "No, I told her we would come on Friday.", "no I told her we would come on Friday")["do"] == "ignore"
    assert fix("type", "hello world", "open notepad and write hello world")["do"] == "type"
    assert fix("open", "word", "start a new game", "Document1 - Word") is None
    opened = lambda app: [{"do": "open", "what": app}]
    assert instant.unfinished("Use the Calculator app to work out 12 times 34 and tell me the result", opened("calculator"))
    assert instant.unfinished("open excel and make a table of my monthly expenses", opened("excel"))
    assert not instant.unfinished("I need to do some statistics, open SPSS for me", opened("spss"))
    assert instant.from_plan({"do": "type", "what": "\neggs"}).arg == "\neggs"
    assert instant.from_plan({"do": "web", "what": "chess website"}).arg == "https://chess.com"


def test_planned_open_continues_on_screen_when_more_was_asked():
    out, did, model = planned("Use the calculator to work out twelve times thirty four", {"do": "open", "what": "calculator"}, turns=[DONE])
    assert did == [("open", "calculator")] and len(model.seen) == 1


class Small:
    """Stands in for our own small model."""
    def __init__(self, *steps, sure=0.99): self.steps, self.sure, self.asked = list(steps), sure, []
    def plan(self, front, title, said): self.asked.append((front, title, said)); return self.steps, self.sure


def small(task, planner, turns=(), desktop=None, answer=None):
    d, m, s = desktop or FakeDesktop(BUTTONS), FakeModel(*turns), Session()
    cfg = Config(); cfg.agent.settle = cfg.agent.open_wait = cfg.agent.patience = 0
    m.plan = [{"do": "say", "what": "from the large one"}]
    a = Agent(cfg, d, m, s, lambda t: s.hear(answer) if answer else None, planner=planner)
    return a.run(task), d.did, m


def test_small_planner_does_the_work_without_the_large_one():
    out, did, m = small("make it stand out would you", Small("press ctrl+b"))
    assert out == "Done." and did == [("key", "ctrl+b")] and not hasattr(m, "planned")
    out, did, m = small("I could do with the browser and some jazz", Small("open chrome", "search youtube: jazz"))
    assert did == [("url", "https://www.youtube.com/results?search_query=jazz", "chrome")]
    out, did, m = small("jot down the two things", Small("type milk\\neggs"))
    assert did == [("type", "milk\neggs")]


def test_large_model_steps_in_when_the_small_one_is_unsure_or_stuck():
    assert small("do something odd", Small("press ctrl+b", sure=0.4))[0] == "from the large one"
    assert small("do something odd", Small("nonsense here"))[0] == "from the large one"
    assert small("start that program", Small("open nope"))[0] == "from the large one"
    out, did, m = small("pick the second result", Small("click Bold", "screen pick the second result"), turns=[DONE])
    assert did == [("click", 15, 5, "left", 1)] and "still to do: pick the second result" in m.seen[0][0]


def test_small_planner_only_gets_what_is_left_and_obeys_the_rules():
    p = Small("press ctrl+b")
    small("open notepad and make it stand out", p)
    assert p.asked[0][2] == "make it stand out"
    assert small("off it goes then", Small("click Send"), answer="no")[1] == []
    assert small("all done for today", Small("quit"), answer="no")[0] == "Okay, I stay."


def test_the_real_small_planner():
    from freefall import planner
    p = planner.Planner()
    for front, said, steps in (("winword", "make this bold please", ["press ctrl+b"]), ("", "Open Chrome and go to chess.com.", ["open chrome", "web chess.com"]),
                               ("", "she told me about it yesterday", ["ignore"]), ("", "remind me in twelve minutes to call Sara", ["timer twelve minutes: call Sara"]),
                               ("notepad", "write Pfeiffer and Hosseinzadeh", ["type Pfeiffer and Hosseinzadeh"]), ("", "کروم رو باز کن", ["open chrome"])):
        got, sure = p.plan(front, "", said)
        assert got == steps and sure > planner.SURE, (said, got, sure)


def test_words_are_repaired_from_what_was_said():
    from freefall.planner import faithful
    assert faithful("type tax", "make a folder called Taxes") == "type Taxes"
    assert faithful("search google: weather vienna", "is it raining in Vienna") == "search google: weather vienna"
    assert faithful("press ctrl+b", "bold") == "press ctrl+b"


def test_lines_of_the_small_model_become_commands():
    from freefall.planner import chess_words, command
    C = instant.Command
    assert command("timer twelve minutes: take the pizza out") == C("timer", "720.0", "take the pizza out")
    assert command("timer an hour and a half").arg == "5400.0" and command("timer یه ربع").arg == "900.0" and command("timer bananas") is None
    assert command("volume mute") == C("key", "volumemute") and command("volume down") == C("volume", "volumedown")
    assert command("web chess.com").arg == "https://chess.com" and "pubmed" in command("search pubmed: statins").arg
    assert "Persian" in command("selection translate persian").arg and "polite" in command("selection rephrase more polite").arg
    assert command("timer") is None and command("open") is None and command("fly away") is None
    assert [chess_words(w) for w in ("e2e4", "knight f3", "castle short", "choose")] == ["e2 to e4", "knight f3", "castle kingside", ""]


def test_settings_remember_the_bar(tmp_path, monkeypatch):
    from freefall.settings import Settings
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert Settings.load().bar == "top"
    Settings(bar="free", bar_x=-300, bar_y=40).save()
    s = Settings.load()
    assert (s.bar, s.bar_x, s.bar_y) == ("free", -300, 40)


def test_a_change_of_mind_is_heard_before_anything_happens():
    for said in ("Open Word, no wait, Excel.", "Open Word, no wait, open Excel", "open word sorry I mean excel", "Open Word. No, I meant Excel."):
        d = FakeDesktop(BUTTONS)
        result, model, *_ = go(said, d)
        assert d.did == [("open", "excel")] and model.seen == [], said
    assert instant.corrected("Search for hotels in Rome, no sorry, in Venice") == "Search for hotels in Rome no wait in Venice"
    assert instant.split("Search for hotels in Rome no wait in Venice")[0] is None
    for plain in ("type I mean it", "tell her no wait there is more", "click the one I mean on the left side of it", "I mean that is nice"):
        assert instant.corrected(plain) == plain
    from freefall.planner import Planner
    assert Planner().plan("", "", "Search for hotels in Rome no wait in Venice")[0] == ["search google: hotels in Venice"]


class Ear:
    def __init__(self, text): self.text, self.hint = text, ""
    def transcribe(self, audio, vad=True):
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


def ears():
    from freefall.engine import Engine
    from freefall.settings import Settings
    from freefall.voice import TwoEars
    e = Engine(Settings(), lambda *a, **k: None, None)
    e._desktop = type("D", (), {"knows_app": staticmethod(lambda n: n in ("notepad", "stata"))})()
    e._load_planner()
    return e, lambda a, b: TwoEars(Ear(a), Ear(b), e.judge).transcribe(None)


def test_two_ears_believe_the_one_that_makes_sense():
    e, hear = ears()
    assert hear("Скольдам.", "Scroll down.") == "Scroll down."
    assert hear("Open NoteCard.", "Open Notepad.") == "Open Notepad." and hear("Open Notepad.", "Open notecad") == "Open Notepad."
    assert hear("Until that.", "Undo that.") == "Undo that." and hear("Shop.", "Stop.") == "Stop."
    e._chess_seen = time.monotonic()  # a chess window is in front
    assert hear("Not to F3.", "Knight to f3.") == "Knight to f3."
    # in ordinary sentences the first one decides, also when the second hears nothing or fails
    assert hear("She told me about it yesterday.", "She sold me a boat yesterday.") == "She told me about it yesterday."
    assert hear("Make a table of my costs", "") == "Make a table of my costs" and hear("Hello there", OSError("broken")) == "Hello there"


def test_a_yes_is_never_guessed_by_the_second_ear():
    e, hear = ears()
    e.session.begin(); e.session.open_question()
    assert hear("Yesterday.", "Yes.") == "Yesterday." and hear("No.", "Yes.") == "No."
    e.session.end(); e.shared.dictating = True
    assert hear("Close the wound with care.", "Close window.") == "Close the wound with care."


def test_persian_uses_tinyasr_and_reads_joined_words():
    from freefall import tinyasr
    from freefall.settings import Settings
    assert Settings(language="fa").config().voice.whisper == ("tinyasr" if tinyasr.available("fa") else "small")
    assert Settings(language="de").config().voice.whisper == "parakeet"
    assert instant.parse("ساعت چنده؟") == instant.Command("time")
    assert instant.parse("ماشین‌حساب رو باز کن").arg == "ماشین حساب"


def test_tinyasr_library():
    import os
    from freefall import tinyasr
    if not tinyasr.available("en"):
        pytest.skip("set FREEFALL_TINYASR to the library to test it here")
    e = tinyasr.TinyEars("en")
    e.hint = "Knight f3"
    assert e.transcribe(np.zeros(16000, np.float32)) == "" and e.transcribe(np.full(400, np.nan, np.float32)) == ""
    assert tinyasr.TinyEars("fa").transcribe(np.random.default_rng(0).normal(0, 0.05, 16000).astype(np.float32)) == ""
