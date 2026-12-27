"""Puts Freefall on the desktop and in the Start menu."""
from pathlib import Path

import comtypes.client

root = Path(__file__).resolve().parent.parent
shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
for place in ("Desktop", "Programs"):
    link = shell.CreateShortcut(str(Path(shell.SpecialFolders(place)) / "Freefall.lnk"))
    link.TargetPath = str(root / ".venv/Scripts/pythonw.exe")
    link.Arguments = f'"{root / "packaging/freefall_app.py"}"'
    link.WorkingDirectory = str(root)
    link.IconLocation = str(root / "freefall/ui/icon.ico")
    link.Save()
