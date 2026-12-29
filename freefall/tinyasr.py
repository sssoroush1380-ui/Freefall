"""A second pair of ears: tinyasr (freefall/tiny/NOTICE.txt). Small, quick, good at Persian, and it can be told which words
to expect. Used through its C interface."""
from __future__ import annotations

import ctypes as C
import json
import os
import threading
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).with_name("tiny")
MODELS = {"en": "en-ru-uk.tzf", "fa": "fa.tzf"}
VERSION = 10


def _library() -> Path:
    return Path(os.environ.get("FREEFALL_TINYASR") or FOLDER / "tinyasr.dll")


def available(language: str) -> bool:
    if not os.environ.get("FREEFALL_TINYASR") and os.name != "nt":
        return False
    return all(p.is_file() for p in (_library(), FOLDER / MODELS[language], FOLDER / "silero_vad.onnx"))


def _load():
    lib = C.CDLL(str(_library()))
    lib.tinyasr_version.restype = C.c_uint32
    if lib.tinyasr_version() != VERSION:
        raise OSError("this is another version of tinyasr")
    for name, result, given in (
            ("load_file", C.c_void_p, [C.c_char_p, C.c_char_p, C.c_char_p, C.c_size_t]),
            ("set_threads", None, [C.c_void_p, C.c_uint32]),
            ("file_new", C.c_void_p, [C.c_void_p, C.c_char_p, C.c_uint32, C.c_char_p, C.c_size_t]),
            ("file_set_context", None, [C.c_void_p, C.c_char_p, C.c_char_p, C.c_char_p, C.c_float]),
            ("file_push", None, [C.c_void_p, C.c_void_p, C.c_size_t]),
            ("file_finish", None, [C.c_void_p]),
            ("file_next", C.c_char_p, [C.c_void_p]),
            ("file_free", None, [C.c_void_p])):
        f = getattr(lib, "tinyasr_" + name)
        f.restype, f.argtypes = result, given
    return lib


def _path(p: Path) -> bytes:
    return str(p).encode("utf-8")


class TinyEars:
    def __init__(self, language: str, threads: int = 2):
        self.language, self.hint = language, ""  # hint: words to expect, separated by spaces
        self._lock = threading.Lock()
        self._lib, error = _load(), C.create_string_buffer(500)
        self._model = self._lib.tinyasr_load_file(_path(FOLDER / MODELS[language]), _path(FOLDER / "silero_vad.onnx"), error, 500)
        if not self._model:
            raise OSError(error.value.decode("utf-8", "replace"))
        self._lib.tinyasr_set_threads(self._model, threads)
        self.transcribe(np.zeros(16000, np.float32))

    def transcribe(self, audio: np.ndarray, vad: bool = True) -> str:
        x = np.ascontiguousarray(np.nan_to_num(np.clip(audio, -1, 1)), np.float32)
        error, words = C.create_string_buffer(500), []
        with self._lock:
            job = self._lib.tinyasr_file_new(self._model, self.language.encode(), 0, error, 500)
            if not job:
                raise OSError(error.value.decode("utf-8", "replace"))
            try:
                if self.hint:
                    self._lib.tinyasr_file_set_context(job, self.hint.encode("utf-8"), None, None, 0)
                self._lib.tinyasr_file_push(job, x.ctypes.data, len(x))
                self._lib.tinyasr_file_finish(job)
                while piece := self._lib.tinyasr_file_next(job):
                    words += [w["text"].strip() for w in json.loads(piece)]
            finally:
                self._lib.tinyasr_file_free(job)
        text = " ".join(w for w in words if w)
        return text[:-3].rstrip() if text.endswith("...") else text  # its sign for "seemed unfinished"
