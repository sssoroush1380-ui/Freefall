# Working on Freefall

## Run it from the source

```bat
git clone https://github.com/sssoroush1380-ui/freefall
cd freefall
py -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python packaging\freefall_app.py
```

There is no Git LFS: the small AI (`freefall/planner/`, 97 MB) and tinyasr (`freefall/tiny/`, 82 MB) are ordinary files in the
repository. Most of the code and tests
also run on Linux and macOS; only controlling the PC needs Windows.

`freefall --text` is a console version, configured by `config.toml` (see `config.example.toml`).

## From your voice to a click

```
microphone > voice.py > session.py > agent.py
                                       1. your shortcuts, chess, fixed commands   instant.py, chess.py     no AI
                                       2. the small AI makes a plan               planner.py               about 0.1 s
                                       3. unsure? the large model makes it        llm.py                   seconds
                                       4. look at the window, act, look again     windows.py, llm.py       slow offline
```

**Two ears.** In English, Parakeet and tinyasr hear every sentence at the same time (`TwoEars` in `voice.py`). `Engine.judge` rates how
much sense each text makes as a command; the second model only wins with a better one. While a question is open or during dictation
Parakeet decides alone, so that a "yes" is never guessed. tinyasr is told which words to expect: keep those lists short, long ones made
it worse. Persian uses tinyasr alone; Whisper is the fallback where its library doesn't load.

Each stage hands on only what it can't do. Every click and key press goes through `Agent._act`, where `safety.py` decides
whether to ask or refuse.

| File | Job |
|---|---|
| `app.py`, `ui/*.qml` | The bar, the drawings on the screen, the settings window (Qt Quick) |
| `engine.py` | Threads: loads the models, runs the tasks, timers. Knows nothing about the interface |
| `voice.py` | Cuts speech out of the microphone signal, recognises it, speaks replies |
| `tinyasr.py` | The second speech model, through its C library |
| `session.py` | Decides whether words are a new task, an answer, a correction or "stop" |
| `agent.py` | The stages above, dictation, selected text, chess moves; the instructions for the large model |
| `instant.py` | Commands understood by rules; checks on the large model's plans |
| `planner.py` | Runs the small AI and turns its lines into commands |
| `actions.py` | The JSON the large model must answer in, read while it is still being written |
| `safety.py` | What needs a "yes" and what is refused |
| `windows.py` | Reads windows through UI Automation; mouse, keyboard, apps, clipboard |
| `takeover.py` | Notices when a person uses mouse or keyboard |
| `chess.py` | Finds the board in a picture, recognises the pieces, understands moves, searches for one |
| `llm.py` | Ollama and OpenAI-compatible providers, streaming |
| `doctor.py`, `settings.py` | What this PC can do; saved settings and keys |
| `packaging/install.py` | Installs and updates in one place |

## Tests

```bat
.venv\Scripts\python -m pytest -q                              rem everywhere, about a minute
.venv\Scripts\python tests\windows_smoke.py desktop            rem these use the real mouse and keyboard:
.venv\Scripts\python tests\windows_smoke.py instant            rem close your work first
.venv\Scripts\python tests\windows_smoke.py live
.venv\Scripts\python tests\windows_smoke.py write gemma4:e4b
.venv\Scripts\python tests\windows_ui.py shots
python tests/render_ui.py shots                                rem pictures of every screen, also on Linux
```

`windows_smoke.py board` needs `npm install --prefix tests --no-save chessground@9 chess.js@1` first.

**GitHub Actions runs only on request.** In a private copy, Windows machines use up the free minutes at double speed. Put
`[test]` in the message of the last commit you push for the quick checks (about 20 machine minutes), or `[test-ai]` to have the
large model carry out tasks too (much longer).

## Common changes

- **A new spoken command:** add it to `parse` in `instant.py`, carry it out in `Agent._instant`, and add a line to
  `test_quick_commands`. If people say it in many ways, also teach it to the small AI.
- **Something the small AI gets wrong:** add varied examples to `training/make_data.py`, never the exact sentences of the exams, and
  train again as described in [training/README.md](../training/README.md).
- **Another online provider:** if it is OpenAI-compatible, one entry in `PROVIDERS` in `settings.py` is enough.
- **The orb:** after editing `ui/orb.frag`, compile it:
  `pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o freefall/ui/orb.frag.qsb freefall/ui/orb.frag` (needs PySide6-Addons).

- **A newer tinyasr:** `packaging/build_tinyasr.sh` rebuilds the library and unpacks the models. Change the commit there and in
  `freefall/tiny/NOTICE.txt`. On Linux the tests use the library that `FREEFALL_TINYASR` points to, and skip it otherwise.

## Make a package

```bash
git archive --format=zip --prefix=Freefall/ -o Freefall.zip HEAD ':!training' ':!tests' ':!.github'
```

If the models didn't change, add `':!freefall/planner' ':!freefall/tiny'`: the update is then only a few hundred kilobytes, and the
installer keeps the installed ones. Such a package is only for people who already have Freefall.

## Licences

The small AI is a modified Gemma 3 270M under the [Gemma Terms of Use](https://ai.google.dev/gemma/terms); keep
`freefall/planner/NOTICE.txt` with it. tinyasr and its models are GPL-3.0 or later. Everything else is GPL-3.0, like python-chess, which it uses. By contributing you agree to
share your changes under the same licence.
