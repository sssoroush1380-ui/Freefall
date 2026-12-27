"""Looks at this PC and says what will run well on it. Nothing leaves the machine."""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
GB = 1024 ** 3
# Families that understand images and answer well as an agent, best first. Custom models come last.
VISION = ("gemma4", "qwen3-vl", "qwen3.5", "gemma3")
SIZES = {"qwen3-vl:2b-instruct": 1.9, "qwen3-vl:4b-instruct": 3.3, "qwen3-vl:8b-instruct": 6.1}
# A VPN or proxy app (Hiddify, for example) must never catch requests to this PC itself.
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
NO_WINDOW = 0x08000000


@dataclass
class PC:
    system: str = ""
    cpu: str = ""
    cores: int = 0
    ram: float = 0
    gpu: str = ""
    vram: float = 0
    disk: float = 0
    microphone: str = ""
    ollama: str = "missing"  # missing | installed | running
    models: tuple[str, ...] = ()  # already downloaded, best first


@dataclass
class Advice:
    mode: str
    model: str
    title: str
    detail: str


def best_installed(models) -> str:
    return next((m for m in models if m.startswith(VISION)), "")


def advise(pc: PC) -> Advice:
    """A model that is already on the disk beats a new download."""
    advice = _advise(pc)
    if have := best_installed(pc.models):
        advice.model = have
        if advice.mode == "online":
            advice.detail = (f"You already have {have}, so offline works too. Without a strong graphics card it needs "
                             "a while per step, so use online for longer tasks.")
    return advice


def _advise(pc: PC) -> Advice:
    """Thresholds leave room for the 8k context and the desktop itself."""
    if pc.vram >= 10:
        return Advice("offline", "qwen3-vl:8b-instruct", "Made for offline",
                      f"{pc.gpu} has room for the larger model. Private, free, no internet.")
    if pc.vram >= 5.5:
        return Advice("offline", "qwen3-vl:4b-instruct", "Offline will run well",
                      f"{pc.gpu} can hold the standard model. Use online for harder tasks.")
    model = "qwen3-vl:4b-instruct" if pc.ram >= 15 else "qwen3-vl:2b-instruct"
    if pc.ram >= 7.5:
        return Advice("online", model, "Online is the better fit",
                      "Without a strong graphics card, offline works but takes many seconds per step.")
    return Advice("online", model, "Use online on this PC", "There is not enough memory for a useful offline model.")


def inspect() -> PC:
    pc = PC(cores=os.cpu_count() or 0, disk=shutil.disk_usage(Path.home()).free / GB)
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        pc.system = f"Windows {'11' if build >= 22000 else '10'} (build {build})"
        pc.cpu, pc.ram = _cpu(), _ram()
        pc.gpu, pc.vram = _gpu()
    else:
        pc.system = platform.platform(terse=True)
    pc.microphone, pc.ollama, pc.models = _microphone(), ollama_state(), installed_models()
    return pc


def _cpu() -> str:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
        return " ".join(winreg.QueryValueEx(k, "ProcessorNameString")[0].split())


def _ram() -> float:
    kb = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb))
    if kb.value:
        return kb.value / 1024 ** 2

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                    *[(f"v{i}", ctypes.c_ulonglong) for i in range(7)]]
    s = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return s.v0 / GB


def _gpu() -> tuple[str, float]:
    """The card with the most memory of its own, read from the driver's registry entry (any vendor, no admin)."""
    import winreg
    best = ("", 0.0)
    root = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for i in range(16):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{root}\{i:04d}") as k:
                name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                try:
                    size = winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
                    size = int.from_bytes(size, "little") if isinstance(size, bytes) else int(size)
                except OSError:
                    size = 0
        except OSError:
            continue
        if not best[0] or size / GB > best[1]:
            best = (name, size / GB)
    return best


def _microphone() -> str:
    try:
        import sounddevice as sd
        return str(sd.query_devices(kind="input")["name"])
    except Exception:  # no device, or no audio system at all
        return ""


def ollama_path() -> str | None:
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    return shutil.which("ollama") or (str(local) if local.is_file() else None)


def ollama_state() -> str:
    try:
        with _direct.open(OLLAMA + "/api/version", timeout=1.5):
            return "running"
    except OSError:
        return "installed" if ollama_path() else "missing"


def installed_models() -> tuple[str, ...]:
    """Read from Ollama's folder, so it works even when Ollama isn't running."""
    root = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama/models") / "manifests/registry.ollama.ai"
    names = set()
    if root.is_dir():
        for file in root.glob("*/*/*"):
            owner, model, tag = file.relative_to(root).parts
            names.add(f"{model}:{tag}" if owner == "library" else f"{owner}/{model}:{tag}")
    try:
        with _direct.open(OLLAMA + "/api/tags", timeout=1.5) as r:
            names |= {m["name"] for m in json.load(r)["models"]}
    except (OSError, ValueError, KeyError):
        pass
    rank = lambda n: next((i for i, family in enumerate(VISION) if n.startswith(family)), len(VISION))
    return tuple(sorted(names, key=lambda n: (rank(n), n)))


def start_ollama() -> None:
    if path := ollama_path():
        subprocess.Popen([path, "serve"], creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install_ollama() -> None:
    subprocess.run(["winget", "install", "-e", "--id", "Ollama.Ollama", "--silent",
                    "--accept-package-agreements", "--accept-source-agreements"],
                   check=True, creationflags=NO_WINDOW)


def pull(model: str, progress) -> None:
    """Download a model through Ollama; progress gets 0..1."""
    request = urllib.request.Request(OLLAMA + "/api/pull", json.dumps({"model": model}).encode(),
                                     {"Content-Type": "application/json"})
    with _direct.open(request, timeout=600) as r:
        for line in r:
            data = json.loads(line)
            if "error" in data:
                raise RuntimeError(data["error"])
            if data.get("total"):
                progress(data.get("completed", 0) / data["total"])
