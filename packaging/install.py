"""Installs or updates Freefall in one permanent place. Run by Install.bat with any Python 3.11+; needs nothing else.

An update copies the changed program files and downloads only what is really new:
- the Python packages, only if the list of them changed
- the speech and AI models are not touched at all: they live elsewhere and the app fetches them when they are missing"""
import ctypes
import filecmp
import hashlib
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
HOME = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Freefall"
PYTHON = HOME / ".venv/Scripts/python.exe"
SKIP = {"__pycache__", ".venv", ".git", ".github", "tests", "training", "docs"}


def running() -> bool:
    handle = ctypes.windll.kernel32.OpenMutexW(0x100000, False, "FreefallApp")
    if handle:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
    return bool(handle)


def close_running() -> None:
    if not running():
        return
    print("Closing the Freefall that is running...")
    event = ctypes.windll.kernel32.OpenEventW(2, False, "FreefallQuit")
    if event:
        ctypes.windll.kernel32.SetEvent(ctypes.c_void_p(event))
    for second in range(120):
        if not running():
            time.sleep(1)  # let go of its files
            return
        if second == 8:
            print("Please quit Freefall (the cross on its bar, or End task in Task Manager). Waiting...")
        time.sleep(1)
    raise SystemExit("Freefall is still running, so its files can't be replaced.")


def copy_program() -> int:
    """Copy new and changed files, remove program files that no longer exist. Parts missing from a small update stay."""
    changed, new = 0, set()
    for file in SOURCE.rglob("*"):
        path = file.relative_to(SOURCE)
        if file.is_dir() or SKIP & set(path.parts):
            continue
        new.add(path)
        target = HOME / path
        if target.exists() and target.stat().st_size == file.stat().st_size and filecmp.cmp(file, target, shallow=False):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, target)
        changed += 1
    for folder in ("freefall", "freefall/ui", "packaging"):
        for old in (HOME / folder).glob("*"):
            if old.is_file() and old.relative_to(HOME) not in new:
                old.unlink()
    return changed


def packages() -> bool:
    """Install the Python packages if the list changed since last time. True if something was installed."""
    wanted = sorted(tomllib.loads((HOME / "pyproject.toml").read_text("utf-8"))["project"]["dependencies"])
    mark, stamp = HOME / ".venv/freefall-packages.txt", hashlib.sha256(repr((wanted, sys.version_info[:2])).encode()).hexdigest()
    if PYTHON.exists() and mark.exists() and mark.read_text() == stamp:
        return False
    if not PYTHON.exists():
        print("Preparing its own Python environment...")
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(HOME / ".venv")], check=True)
    print("Downloading the parts it needs. Only new or changed ones, but the first time that is about 300 MB...")
    subprocess.run([str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *wanted], check=True)
    mark.write_text(stamp)
    return True


def main() -> None:
    first = not PYTHON.exists()
    close_running()
    HOME.mkdir(parents=True, exist_ok=True)
    changed = copy_program() if SOURCE != HOME.resolve() else 0
    downloaded = packages()
    if not (HOME / "freefall/planner/model.onnx.data").exists():
        print("Note: this package has no small AI in it. Freefall works, but plans more slowly.")
    subprocess.run([str(PYTHON), str(HOME / "packaging/shortcut.py")], check=True)
    print(f"\n{'Installed' if first else 'Updated'}: {changed} files changed, " + ("new parts downloaded." if downloaded else "nothing had to be downloaded."))
    print("Open Freefall from your desktop. You can delete the folder you installed from.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(f"\nThat didn't work: {e}")
