"""The real Windows desktop: UI Automation to see, SendInput to act."""
from __future__ import annotations

import contextlib
import ctypes
import difflib
import io
import json
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes as w

import comtypes
import comtypes.client
import mss
import numpy as np
from PIL import Image

from .desktop import Context, Element, Observation

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = w.HWND
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
kernel32.CloseHandle.argtypes = [w.HANDLE]

user32.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, w.LONG]
user32.SetForegroundWindow.argtypes = [w.HWND]

user32.IsWindowVisible.argtypes = [w.HWND]
user32.OpenClipboard.argtypes = [w.HWND]
user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [w.UINT], w.HANDLE
user32.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [w.UINT, ctypes.c_size_t], w.HANDLE
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [w.HANDLE], ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [w.HANDLE]

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", w.DWORD), ("u", _U)]


user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.VkKeyScanW.argtypes = [w.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short

VK = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
      "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25,
      "right": 0x27, "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
      "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "nexttrack": 0xB0, "previoustrack": 0xB1, "playpause": 0xB3,
      "printscreen": 0x2C, "plus": 0xBB, "minus": 0xBD,
      **{f"f{i}": 0x6F + i for i in range(1, 13)}}
EXTENDED = {"delete", "insert", "home", "end", "pageup", "pagedown", "up", "down", "left", "right", "win", "printscreen", "volumemute", "volumedown",
            "volumeup", "nexttrack", "previoustrack", "playpause"}
GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED = -20, 0x20, 0x80000
KEYUP, UNICODE, EXTENDEDKEY = 0x2, 0x4, 0x1

# UI Automation control type ids
INTERACTIVE = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Link",
               50007: "ListItem", 50011: "MenuItem", 50013: "RadioButton", 50015: "Slider", 50016: "Spinner",
               50019: "Tab", 50024: "TreeItem", 50029: "DataItem", 50030: "Document", 50031: "SplitButton"}
TEXT = 50020
P_TYPE, P_NAME, P_RECT, P_ENABLED, P_OFFSCREEN, P_PASSWORD = 30003, 30005, 30001, 30010, 30022, 30019
P_VALUE, TEXT_PATTERN = 30045, 10014
CLUTTER = {"System", "Minimize", "Maximize", "Restore", "Minimieren", "Maximieren"}  # in every window, rarely wanted
MAX_ELEMENTS, MAX_TEXTS, MAX_VALUES = 100, 40, 8


def _send(*inputs: INPUT) -> None:
    array = (INPUT * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT)) != len(inputs):
        raise OSError("Windows blocked the input (is the target app running as administrator?)")


def _mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    return INPUT(type=0, mi=MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0))


def _key(vk: int, scan: int, flags: int) -> INPUT:
    return INPUT(type=1, ki=KEYBDINPUT(vk, scan, flags, 0, 0))


def _clean(name: str | None, limit: int = 80) -> str:
    return " ".join((name or "").split())[:limit].replace('"', "'")


def _closest(name: str, names: list[str]) -> str | None:
    """Forgiving about how names are heard: "end note", "S P S S", "note pad"."""
    squash = lambda t: re.sub(r"[^\w]+", "", t.lower())
    want, plain = squash(name), name.lower().strip()
    if not want:
        return None
    keys = {n: squash(n) for n in names}
    for test in (lambda n: keys[n] == want, lambda n: plain in n.split(), lambda n: keys[n].startswith(want),
                 lambda n: len(want) > 4 and want in keys[n]):
        if found := [n for n in names if test(n)]:
            return min(found, key=len)
    close = difflib.get_close_matches(want, list(keys.values()), 1, 0.75)
    return next(n for n in names if keys[n] == close[0]) if close else None


class WindowsDesktop:
    """Create and use it on one thread: the COM objects belong to that thread."""

    def __init__(self):
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2: real pixels
        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self._U = U
        self._uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        self._mss = mss.mss()
        self._apps: dict[str, str] | None = None
        self._apps_lock = threading.Lock()
        self.limit = MAX_ELEMENTS
        self.own_windows: list[int] = []  # our floating bar: clicks must land on what is under it
        # One cached query instead of a slow cross-process call per property.
        self._cache = self._uia.CreateCacheRequest()
        for p in (P_TYPE, P_NAME, P_RECT, P_ENABLED, P_PASSWORD, P_VALUE):
            self._cache.AddProperty(p)
        self._visible = self._uia.CreatePropertyCondition(P_OFFSCREEN, False)

    # --- seeing ---

    def context(self) -> Context:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return Context()
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title, 512)
        ctx = Context(window=hwnd, title=_clean(title.value, 120), process=self._process(hwnd))
        try:
            f = self._uia.GetFocusedElement()
            ctx.focused, ctx.focused_password = _clean(f.CurrentName), bool(f.CurrentIsPassword)
        except (comtypes.COMError, ValueError):  # ValueError: nothing has focus
            pass
        return ctx

    @staticmethod
    def title() -> str:
        """Safe to call from any thread."""
        text = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(user32.GetForegroundWindow(), text, 512)
        return text.value

    def _process(self, hwnd: int) -> str:
        pid = w.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return ""
        try:
            size = w.DWORD(1024)
            path = ctypes.create_unicode_buffer(size.value)
            ok = kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
            return os.path.basename(path.value) if ok else ""
        finally:
            kernel32.CloseHandle(handle)

    def observe(self) -> Observation:
        ctx = self.context()
        obs = Observation(ctx, screen=self._monitor(ctx.window))
        if not ctx.window:
            return obs
        try:
            root = self._uia.ElementFromHandle(ctx.window)
            found = root.FindAllBuildCache(self._U.TreeScope_Descendants, self._visible, self._cache)
            count = found.Length
        except (comtypes.COMError, ValueError):
            return obs
        L, T, R, B = obs.screen
        values = 0
        frame = w.RECT()
        user32.GetWindowRect(ctx.window, ctypes.byref(frame))
        for i in range(count):
            try:
                e = found.GetElement(i)
                kind, name, r = e.CachedControlType, _clean(e.CachedName), e.CachedBoundingRectangle
                enabled, password = e.CachedIsEnabled, bool(e.CachedIsPassword)
            except (comtypes.COMError, ValueError):
                continue
            rect = (max(r.left, L), max(r.top, T), min(r.right, R), min(r.bottom, B))
            if rect[2] - rect[0] < 3 or rect[3] - rect[1] < 3:
                continue
            if kind in INTERACTIVE and enabled and (name or kind in (50004, 50030)):
                if len(obs.elements) < self.limit and name not in CLUTTER \
                        and not (kind == 50000 and r.right >= frame.right - 24 and r.bottom <= frame.top + 64 and r.right - r.left < 80):  # the X
                    value = None
                    if kind in (50004, 50030) and not password and values < MAX_VALUES:
                        value, values = self._value(e, kind), values + 1
                    obs.elements.append(Element(len(obs.elements) + 1, INTERACTIVE[kind], name, rect, password, value))
            elif kind == TEXT and name and len(obs.texts) < MAX_TEXTS and name not in obs.texts:
                obs.texts.append(name)
        return obs

    def _value(self, e, kind: int) -> str | None:
        """A field's contents, shortened, so the model can see what is already typed."""
        try:
            pattern = e.GetCurrentPattern(TEXT_PATTERN) if kind == 50030 else None
            if pattern:
                text = pattern.QueryInterface(self._U.IUIAutomationTextPattern).DocumentRange.GetText(2000)
            else:
                text = e.GetCachedPropertyValue(P_VALUE)
        except (comtypes.COMError, ValueError):
            return None
        text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        return text if len(text) <= 400 else f"{text[:200]} ... {text[-180:]}"

    def _monitor(self, hwnd: int) -> tuple[int, int, int, int]:
        """The monitor that shows the middle of the active window."""
        r = w.RECT()
        monitors = self._mss.monitors[1:]
        chosen = monitors[0]
        if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(r)):
            x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
            for m in monitors:
                if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                    chosen = m
        return (chosen["left"], chosen["top"], chosen["left"] + chosen["width"], chosen["top"] + chosen["height"])

    def screenshot(self, screen: tuple[int, int, int, int]) -> bytes:
        shot = self._mss.grab(screen)
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        image.thumbnail((1280, 1280))
        out = io.BytesIO()
        image.save(out, "JPEG", quality=80)
        return out.getvalue()

    def pixels(self, screen: tuple[int, int, int, int]) -> np.ndarray:
        shot = self._mss.grab(screen)
        return np.frombuffer(shot.rgb, np.uint8).reshape(shot.height, shot.width, 3)

    # --- acting ---

    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        down, up = (0x2, 0x4) if button == "left" else (0x8, 0x10)
        with self._shield((x, y)):
            self._move(x, y)
            time.sleep(0.02)
            for _ in range(count):
                _send(_mouse(down), _mouse(up))
                time.sleep(0.03)

    def drag(self, x: int, y: int, x2: int, y2: int) -> None:
        with self._shield((x, y), (x2, y2)):
            self._move(x, y)
            time.sleep(0.03)
            _send(_mouse(0x2))
            try:
                for i in range(1, 13):  # many small steps: apps ignore a jump
                    self._move(x + (x2 - x) * i // 12, y + (y2 - y) * i // 12)
                    time.sleep(0.012)
                time.sleep(0.05)
            finally:
                _send(_mouse(0x4))

    @staticmethod
    def _move(x: int, y: int) -> None:
        # SendInput rather than SetCursorPos: its events carry the "injected" flag that takeover.py relies on.
        left, top, width, height = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        nx = ((x - left) * 65536 + 32768) // width
        ny = ((y - top) * 65536 + 32768) // height
        _send(_mouse(0x8000 | 0x4000 | 0x0001, nx, ny))

    @contextlib.contextmanager
    def _shield(self, *points):
        """Let the mouse reach what is under our own bar."""
        covering = [h for h in self.own_windows if any(self._covers(h, *p) for p in points)]
        styles = [user32.GetWindowLongW(h, GWL_EXSTYLE) for h in covering]
        for h, s in zip(covering, styles):
            user32.SetWindowLongW(h, GWL_EXSTYLE, s | WS_EX_TRANSPARENT | WS_EX_LAYERED)
        try:
            yield
            if covering:
                time.sleep(0.05)
        finally:
            for h, s in zip(covering, styles):
                user32.SetWindowLongW(h, GWL_EXSTYLE, s)

    @staticmethod
    def _covers(hwnd: int, x: int, y: int) -> bool:
        r = w.RECT()
        return bool(user32.GetWindowRect(hwnd, ctypes.byref(r))) and r.left <= x < r.right and r.top <= y < r.bottom

    def type_text(self, text: str) -> None:
        for ch in text.replace("\r\n", "\n"):
            if ch in "\n\t":
                self.press(["enter" if ch == "\n" else "tab"])
                continue
            raw = ch.encode("utf-16-le")
            units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
            _send(*[_key(0, u, UNICODE | up) for u in units for up in (0, KEYUP)])
            time.sleep(0.004)

    def press(self, keys: list[str]) -> None:
        codes = []
        for k in keys:
            if k in VK:
                codes.append((VK[k], EXTENDEDKEY if k in EXTENDED else 0))
            else:
                scan = user32.VkKeyScanW(k)
                if scan == -1:
                    raise OSError(f"this keyboard layout has no key {k!r}")
                if scan & 0x100 and "shift" not in keys:
                    codes.append((VK["shift"], 0))
                codes.append((scan & 0xFF, 0))
        _send(*[_key(vk, 0, f) for vk, f in codes], *[_key(vk, 0, f | KEYUP) for vk, f in reversed(codes)])

    def scroll(self, amount: int) -> None:
        _send(_mouse(0x0800, data=120 * amount))

    def open_app(self, name: str) -> str | None:
        """Launch only what the Start menu lists; the spoken name is never run as a command."""
        with self._apps_lock:
            if self._apps is None:
                self._apps = self._start_menu()
        match = _closest(name, list(self._apps))
        if not match:
            return None
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + self._apps[match]])
        return match

    def knows_app(self, name: str) -> bool:
        """Is there an installed app of exactly this name? Safe from any thread."""
        squash = lambda t: re.sub(r"[^\w]+", "", t.lower())
        want = squash(name)
        return bool(want) and any(want == squash(n) or want in map(squash, n.split()) for n in list(self._apps or ()))

    def load_apps(self) -> None:
        """Ahead of time and on any thread: asking Windows for the list takes seconds."""
        with self._apps_lock:
            if self._apps is None:
                self._apps = self._start_menu()

    def open_url(self, url: str, browser: str = "") -> None:
        """In the browser asked for, else the one in front, else the default."""
        if not url.startswith("https://"):
            raise ValueError("only https addresses")
        front = self._process(user32.GetForegroundWindow()).lower().removesuffix(".exe")
        for name in (browser, front):
            if name in ("chrome", "msedge", "firefox", "brave", "opera") and (path := self._program(name + ".exe")):
                subprocess.Popen([path, url])
                return
        os.startfile(url)

    @staticmethod
    def _program(exe: str) -> str:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                path = winreg.QueryValue(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
                if os.path.isfile(path):
                    return path
            except OSError:
                pass
        return ""

    def windows(self) -> dict[str, int]:
        """Open windows by title and by program name, front to back."""
        found: dict[str, int] = {}

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def each(hwnd, _):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            tool = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0x80
            if user32.IsWindowVisible(hwnd) and title.value and not tool:
                for key in (title.value.lower(), self._process(hwnd).lower().removesuffix(".exe")):
                    found.setdefault(key, hwnd)
            return True
        user32.EnumWindows(each, 0)
        return found

    def switch_to(self, name: str) -> bool:
        found = self.windows()
        key = _closest(name, list(found)) or next((k for k in found if name.lower() in k), None)
        if key is None:
            return False
        hwnd = w.HWND(found[key])
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)
        self.press(["alt"])  # Windows only lets the program with the latest input change the front window
        user32.SetForegroundWindow(hwnd)
        for _ in range(20):
            if user32.GetForegroundWindow() == found[key]:
                return True
            time.sleep(0.03)
        return False

    def minimize(self) -> None:
        user32.ShowWindow(w.HWND(user32.GetForegroundWindow()), 6)

    def selected_text(self) -> str:
        """Copy the selection, read it, and put the old clipboard text back."""
        before, count = self._clipboard(), user32.GetClipboardSequenceNumber()
        self.press(["ctrl", "c"])
        for _ in range(30):
            time.sleep(0.025)
            if user32.GetClipboardSequenceNumber() != count:
                break
        else:
            return ""
        time.sleep(0.05)
        text = self._clipboard() or ""
        if before is not None:
            self._set_clipboard(before)
        return text.strip()

    @staticmethod
    def _open_clipboard() -> bool:
        for _ in range(20):  # another program may be using it
            if user32.OpenClipboard(None):
                return True
            time.sleep(0.02)
        return False

    def _clipboard(self) -> str | None:
        if not self._open_clipboard():
            return None
        try:
            handle = user32.GetClipboardData(13)
            pointer = kernel32.GlobalLock(handle) if handle else None
            if not pointer:
                return None
            try:
                return ctypes.wstring_at(pointer)
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def _set_clipboard(self, text: str) -> None:
        data = ctypes.create_unicode_buffer(text)
        if not self._open_clipboard():
            return
        try:
            user32.EmptyClipboard()
            handle = kernel32.GlobalAlloc(2, ctypes.sizeof(data))
            ctypes.memmove(kernel32.GlobalLock(handle), data, ctypes.sizeof(data))
            kernel32.GlobalUnlock(handle)
            user32.SetClipboardData(13, handle)
        finally:
            user32.CloseClipboard()

    @staticmethod
    def _start_menu() -> dict[str, str]:
        script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                  "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)")
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                             capture_output=True, timeout=30, creationflags=0x08000000).stdout
        apps = json.loads(out.decode("utf-8-sig") or "[]")
        return {a["Name"].lower(): a["AppID"] for a in apps}
