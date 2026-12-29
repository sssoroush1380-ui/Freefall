"""Speech in (Whisper) and out (the built-in Windows voice). Both run on this PC."""
from __future__ import annotations

import collections
import os
import queue
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from typing import Callable

import numpy as np

from . import tinyasr
from .config import VoiceConfig

RATE = 16000
BLOCK = 480  # 30 ms


PARAKEET = ("nemo-parakeet-tdt-0.6b-v3", "istupakov/parakeet-tdt-0.6b-v3-onnx")
PARAKEET_FILES = ["*.int8.onnx", "vocab.txt", "config.json"]


def Transcriber(cfg: VoiceConfig, download: bool = False, judge: Callable[[str], int] | None = None):
    """English: Parakeet and tinyasr together. Persian: tinyasr. Other European languages: Parakeet. Whisper is the fallback."""
    if cfg.whisper == "tinyasr":
        try:
            return tinyasr.TinyEars("fa", threads=_cores())
        except (OSError, AttributeError) as e:
            print(f"tinyasr doesn't work here, using Whisper: {e}", flush=True)
            return Whisper(replace(cfg, whisper="small"), download)
    if cfg.whisper != "parakeet":
        return Whisper(cfg, download)
    main = Parakeet(cfg, download)
    if judge and cfg.language in ("", "en") and tinyasr.available("en"):
        try:
            return TwoEars(main, tinyasr.TinyEars("en"), judge)
        except (OSError, AttributeError) as e:
            print(f"listening with one model only: {e}", flush=True)
    return main


def _cores() -> int:
    return max(2, min(6, (os.cpu_count() or 4) // 2))  # real cores; more only get in each other's way


class TwoEars:
    """Two models hear the same sentence, and the one that heard something Freefall can act on is believed. In doubt it is
    the first: it makes fewer mistakes in ordinary sentences. judge says how much sense a text makes, 0 to 3."""

    def __init__(self, first, second, judge: Callable[[str], int]):
        self._first, self._second, self._judge = first, second, judge
        self._pool = ThreadPoolExecutor(1)

    @property
    def hint(self) -> str:
        return self._second.hint

    @hint.setter
    def hint(self, words: str) -> None:
        self._second.hint = words or ""

    def transcribe(self, audio: np.ndarray, vad: bool = True) -> str:
        other = self._pool.submit(self._second.transcribe, audio)
        one = self._first.transcribe(audio)
        try:
            two = other.result(timeout=10)
        except Exception as e:  # one good ear is enough
            print(f"the second model failed: {e}", flush=True)
            return one
        return two if two and self._judge(two) > self._judge(one) else one


def downloaded(name: str) -> bool:
    try:
        if name == "tinyasr":
            return tinyasr.available("fa")  # comes with Freefall
        if name == "parakeet":
            _parakeet_folder(False)
        else:
            from faster_whisper.utils import download_model
            download_model(name, local_files_only=True)
        return True
    except Exception:  # any failure means the same thing: it has to be downloaded
        return False


def _parakeet_folder(download: bool) -> str:
    from pathlib import Path
    from huggingface_hub import snapshot_download
    folder = snapshot_download(PARAKEET[1], allow_patterns=PARAKEET_FILES, local_files_only=not download)
    if len(list(Path(folder).glob("*.int8.onnx"))) < 2 or not (Path(folder) / "vocab.txt").exists():
        raise FileNotFoundError("the speech model is incomplete")
    return folder


class Parakeet:
    """English, German and 23 other European languages, told apart by itself."""

    def __init__(self, cfg: VoiceConfig, download: bool = False):
        import onnx_asr
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = _cores()
        self.hint: str | None = None  # not used by this model
        self._lock = threading.Lock()
        self._model = onnx_asr.load_model(PARAKEET[0], _parakeet_folder(download), quantization="int8", sess_options=options,
                                          providers=["CPUExecutionProvider"])
        self.transcribe(np.zeros(RATE, np.float32))  # the first call is slow: get it over with

    def transcribe(self, audio: np.ndarray, vad: bool = True) -> str:
        with self._lock:
            quiet = np.zeros(RATE // 5, np.float32)  # a little silence keeps the first and last word whole
            return str(self._model.recognize(np.concatenate([quiet, audio, quiet]), sample_rate=RATE)).strip()


class Whisper:
    def __init__(self, cfg: VoiceConfig, download: bool = False):
        from faster_whisper import WhisperModel
        self.language = cfg.language or None
        self.hint: str | None = None  # not used: a list of words makes Whisper repeat them
        self._detected: str | None = None
        self._lock = threading.Lock()
        device = cfg.device
        if device == "auto":
            import ctranslate2
            device = "cuda" if ctranslate2.get_cuda_device_count() else "cpu"
        # local_files_only: only `freefall setup` may ever use the network.
        load = lambda d: WhisperModel(cfg.whisper, device=d, compute_type="int8", cpu_threads=min(6, os.cpu_count() or 4),
                                      local_files_only=not download)
        try:
            self._model = load(device)
            self._run(np.zeros(RATE, np.float32), "en", False)  # missing CUDA libraries only show up here
        except RuntimeError:
            if device == "cpu" or cfg.device == "cuda":
                raise
            self._model = load("cpu")

    def transcribe(self, audio: np.ndarray, vad: bool = True) -> str:
        with self._lock:
            # Detecting the language doubles the time, so it is done once and repeated only when the words come out doubtful.
            language = self.language or self._detected
            segments, info = self._run(audio, language, vad)
            if not self.language:
                if language and segments and min(s.avg_logprob for s in segments) < -0.7:
                    segments, info = self._run(audio, None, vad)
                if segments and info.language_probability > 0.8:
                    self._detected = info.language
        return " ".join(s.text.strip() for s in segments
                        if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0).strip()

    def _run(self, audio, language, vad):
        segments, info = self._model.transcribe(audio, language=language, beam_size=1, vad_filter=vad,
                                                condition_on_previous_text=False, without_timestamps=True)
        return list(segments), info


class Endpointer:
    """Cuts an open microphone into utterances by loudness; Whisper's own VAD then drops non-speech."""

    def __init__(self, silence: float = 0.6, max_length: float = 30):
        self._silence, self._max = int(silence * RATE / BLOCK), int(max_length * RATE / BLOCK)
        self._floor = 0.003
        self._pre: collections.deque = collections.deque(maxlen=12)
        self._blocks: list[np.ndarray] = []
        self._loud = self._quiet = 0

    @property
    def active(self) -> bool:
        return bool(self._blocks)

    @property
    def pausing(self) -> bool:
        """True at the moment a pause has lasted a quarter of a second: probably, but not surely, the end."""
        return bool(self._blocks) and self._quiet == 8

    @property
    def quiet(self) -> bool:
        return self._quiet >= 8

    def so_far(self) -> np.ndarray:
        return np.concatenate(self._blocks)

    def feed(self, block: np.ndarray) -> np.ndarray | None:
        level = float(np.sqrt(np.mean(block ** 2)))
        speech = level > max(self._floor * 3, 0.008)
        if not self._blocks:
            self._pre.append(block)
            self._loud = self._loud + 1 if speech else 0
            if not speech:
                self._floor = 0.95 * self._floor + 0.05 * level
            if self._loud >= 5:
                self._blocks, self._quiet = list(self._pre), 0
                self._pre.clear()
            return None
        self._blocks.append(block)
        self._quiet = 0 if speech else self._quiet + 1
        if self._quiet >= self._silence or len(self._blocks) >= self._max:
            return self.flush()
        return None

    def flush(self) -> np.ndarray:
        audio = np.concatenate(self._blocks) if self._blocks else np.zeros(0, np.float32)
        self._blocks, self._loud, self._quiet = [], 0, 0
        return audio


# What Whisper tends to "hear" in noise, music and silence. Never worth acting on.
_PHANTOM = {"", "yeah", "mhm", "mm hmm", "mmhmm", "uh huh", "hm", "huh", "right", "yes", "no", "and", "a", "i", "you", "thank you", "thanks", "thank you very much", "thanks for watching", "thank you for watching",
            "bye", "bye bye", "okay", "oh", "hmm", "mm", "uh", "um", "ah", "so", "the", "music", "applause",
            "please subscribe", "subtitles by the amara org community", "vielen dank", "danke", "tschüss",
            "untertitel der amara org community", "untertitel im auftrag des zdf für funk 2017", "untertitelung des zdf 2020",
            "موسیقی", "ممنون", "متشکرم"}


def is_phantom(text: str) -> bool:
    from .session import normalise
    words = normalise(text)
    return words in _PHANTOM or len(words) < 2


def strip_wake_word(text: str, wake: str) -> str | None:
    """The command after the wake word, or None if the speech wasn't meant for us."""
    if not wake:
        return text.strip() or None
    m = re.match(rf"\W*(?:hey |ok |okay )?{re.escape(wake)}\b\W*(.*)", text, re.I | re.S)
    return m[1].strip() or None if m else None


class Speaker:
    """Windows SAPI on its own thread. `speaking` lets the open mic ignore our own voice."""

    def __init__(self):
        self._queue: queue.Queue[str] = queue.Queue()
        self.speaking = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def say(self, text: str) -> None:
        self.speaking.set()
        self._queue.put(text)

    def _loop(self) -> None:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        voice = comtypes.client.CreateObject("SAPI.SpVoice")
        while True:
            text = self._queue.get()
            try:
                voice.Speak(text, 16)  # 16: plain text, never parsed as XML
            except comtypes.COMError:
                pass  # no audio device; the console still shows the text
            if self._queue.empty():
                time.sleep(0.2)  # let the room go quiet
                self.speaking.clear()


class Listener:
    def __init__(self, cfg: VoiceConfig, transcriber: Transcriber, on_text: Callable[[str], None],
                 awake: Callable[[], bool], speaking: Callable[[], bool], log: Callable[[str], None],
                 on_level: Callable[[float], None] = lambda v: None,
                 on_state: Callable[[str], None] = lambda s: None):
        self.cfg, self._stt, self._on_text = cfg, transcriber, on_text
        self._awake, self._speaking, self._log = awake, speaking, log
        self._audio: queue.Queue = queue.Queue()
        self._on_level, self._on_state = on_level, on_state
        self._ptt = False
        self.muted = False
        self._tap = 0.0  # tap-to-talk: listening until this time, or until the sentence ends

    def start(self) -> None:
        import sounddevice as sd
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                                      callback=self._block)
        self._stream.start()
        self.start_worker()

    def start_worker(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stream.close()

    def tap(self) -> None:
        """Always listening: pause or resume. Otherwise: listen for one sentence; tapping again cancels."""
        if self.cfg.input == "open":
            self.mute(not self.muted)
            return
        self._tap = 0.0 if self._tap else time.monotonic() + 8
        self._on_state("listening" if self._tap else "silence")

    def hint(self, words: str | None) -> None:
        self._stt.hint = words

    def mute(self, on: bool) -> None:
        self.muted = on
        self._on_state("muted" if on else "silence")

    def push_to_talk(self, held: bool) -> None:
        self._ptt = held
        self._on_state("listening" if held else "heard")
        if not held:
            self._audio.put(None)  # end of utterance

    def _block(self, data, frames, when, status) -> None:
        if self.muted:
            return
        if self._ptt or self._tap or (self.cfg.input == "open" and not self._speaking()):
            self._on_level(min(1.0, float(np.sqrt(np.mean(data ** 2))) * 9))
        if self._ptt and self.cfg.input != "open":
            self._audio.put(data[:, 0].copy())
        elif (self.cfg.input == "open" or self._tap) and not self._speaking():
            self._audio.put(data[:, 0].copy())

    def _loop(self) -> None:
        endpointer, held = Endpointer(), []
        early: Future | None = None  # recognition begun during the pause, thrown away if speech goes on
        worker = ThreadPoolExecutor(1)
        while True:
            block = self._audio.get()
            tapped = False
            if self.cfg.input == "open" or (self._tap and not self._ptt):
                was = endpointer.active
                audio = endpointer.feed(block) if block is not None else None
                if self.cfg.input == "open" and endpointer.active and not was:
                    self._on_state("listening")
                elif self.cfg.input == "open" and audio is not None:
                    self._on_state("heard")
                if endpointer.pausing:
                    early = worker.submit(self._stt.transcribe, endpointer.so_far())
                elif audio is None and not endpointer.quiet:
                    early = None
                if self._tap and (audio is not None or (not endpointer.active and time.monotonic() > self._tap)):
                    tapped, self._tap = True, 0.0
                    self._on_state("heard" if audio is not None else "silence")
            elif block is not None:
                held.append(block)
                continue
            else:
                audio, held = (np.concatenate(held) if held else None), []
            if audio is None:
                continue
            if len(audio) < RATE * 0.25:
                self._on_state("silence")
                continue
            try:
                begun, early = early, None
                started = time.monotonic()
                text = begun.result() if begun else self._stt.transcribe(audio)
                self._log(f"recognised {len(audio) / RATE:.1f}s of speech, waited {time.monotonic() - started:.2f}s")
            except Exception as e:  # one bad utterance must not end listening
                self._log(f"speech recognition failed: {e}")
                continue
            if self.cfg.input == "open" and text and not tapped:
                command = strip_wake_word(text, self.cfg.wake_word)
                # "okay" is noise when nothing is going on, but an answer when a question is open.
                if not self._awake() and (command is None or is_phantom(command)):
                    self._on_state("silence")
                    continue
                text = command or text
            if text:
                # An open microphone also hears private conversations: never write those down.
                self._log(f"heard {len(text.split())} words" if self.cfg.input == "open" else f"heard: {text}")
                self._on_text(text)
            else:
                self._on_state("silence")
