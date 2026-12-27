"""Entry point of the packaged app. It has no console, so the log opens before anything can fail."""
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
folder = Path(os.environ["APPDATA"]) / "Freefall"
folder.mkdir(parents=True, exist_ok=True)
if (folder / "log.txt").exists():
    try:
        (folder / "log.txt").replace(folder / "log-previous.txt")
    except OSError:
        pass  # another copy is running and holds it
sys.stdout = sys.stderr = open(folder / "log.txt", "w", encoding="utf-8", buffering=1)
try:
    from freefall.app import main
    code = main()
except Exception:
    traceback.print_exc()
    if "--selftest" not in sys.argv:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"Freefall couldn't start. Details are in\n{folder / 'log.txt'}", "Freefall", 0x10)
    code = 1
sys.stdout.flush()
os._exit(code)
