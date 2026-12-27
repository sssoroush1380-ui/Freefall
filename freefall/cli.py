from __future__ import annotations

import argparse
import os
import queue
import sys
import threading

from .agent import SYSTEM
from .config import Config, load
from .llm import Model, ModelError
from .session import Session


def log(text: str) -> None:
    print(text, flush=True)


def setup(cfg: Config) -> int:
    """The only command that downloads anything."""
    import subprocess
    from .voice import Transcriber
    log(f"Downloading the speech model ({cfg.voice.whisper})...")
    Transcriber(cfg.voice, download=True)
    if cfg.mode == "offline":
        log(f"Downloading the agent model ({cfg.model.name})...")
        try:
            subprocess.run(["ollama", "pull", cfg.model.name], check=True)
        except FileNotFoundError:
            log("Ollama is not installed. Get it from https://ollama.com/download, then run setup again.")
            return 1
        except subprocess.CalledProcessError:
            return 1
    log("Ready. You can disconnect from the internet and run: freefall")
    return 0


def run(cfg: Config, text_only: bool, once: str | None) -> int:
    if sys.platform != "win32":
        log("Freefall controls Windows, so it only runs there.")
        return 1
    from .agent import Agent
    from .takeover import Takeover
    from .windows import WindowsDesktop

    session, model = Session(), Model(cfg)
    if cfg.mode == "online":
        log("ONLINE MODE: window contents and screenshots are sent to " + cfg.model.base_url)
    log("Loading the agent model...")
    try:
        model.warm_up(SYSTEM)
    except ModelError as e:
        log(f"{e}\nIs Ollama running, and did you run `freefall setup`?")
        return 1

    speaker = listener = None
    if cfg.voice.speak and not text_only and not once:
        from .voice import Speaker
        speaker = Speaker()

    def say(text: str) -> None:
        log(f"> {text}")
        if speaker:
            speaker.say(text)

    ptt = ""
    if not text_only and not once:
        from .voice import Listener, Transcriber
        log("Loading the speech model...")
        listener = Listener(cfg.voice, Transcriber(cfg.voice), session.hear, lambda: session.expecting,
                            lambda: bool(speaker and speaker.speaking.is_set()), log)
        listener.start()
        if cfg.voice.input == "ptt":
            ptt = cfg.voice.ptt_key

    # With typed input the keyboard is how you talk to it, so there only the console's own text counts.
    takeover = None
    if not text_only:
        takeover = Takeover(session.takeover, ptt, listener.push_to_talk if listener else None)
        takeover.start()

    agent = Agent(cfg, WindowsDesktop(), model, session, say, log)
    if once:
        result = agent.run(once)
        takeover.stop()
        return 0 if not result.startswith(("Stopped", "I can't", "I'm stuck", "I ran out")) else 2

    if text_only:
        def typed():
            for line in sys.stdin:
                session.hear(line)
        threading.Thread(target=typed, daemon=True).start()
        log("Type a command. Type stop to interrupt, Ctrl+C to quit.")
    elif ptt:
        log(f"Hold {ptt} and speak. Say stop, or just use your mouse or keyboard, to interrupt. Ctrl+C quits.")
    else:
        log(f'Say "{cfg.voice.wake_word}, ..." to start. Say stop, or use your mouse or keyboard, to interrupt.')
    try:
        while True:
            try:
                agent.run(session.tasks.get(timeout=0.2))
            except queue.Empty:
                pass
            except OSError as e:
                say(f"That failed: {e}")
    except KeyboardInterrupt:
        return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="freefall", description="Offline, voice-driven computer use for Windows.")
    p.add_argument("command", nargs="?", choices=["run", "setup"], default="run")
    p.add_argument("--config", help="path to a config.toml")
    p.add_argument("--text", action="store_true", help="type commands instead of speaking")
    p.add_argument("--once", metavar="TASK", help="do one task and exit")
    args = p.parse_args(argv)
    try:
        cfg = load(args.config)
    except (ValueError, OSError) as e:
        p.error(str(e))
    if args.command == "setup":
        return setup(cfg)
    if cfg.mode == "offline":
        os.environ["HF_HUB_OFFLINE"] = "1"
    return run(cfg, args.text, args.once)
