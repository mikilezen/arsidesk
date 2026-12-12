"""Thin ctypes helpers for things UI Automation does not give us. Safe to import on any OS."""

from __future__ import annotations

import ctypes
import os
import platform
import sys
from typing import Any

from .errors import PlatformError

IS_WINDOWS = os.name == "nt"

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

# Win32 system cursor ids -> friendly names.
_SYSTEM_CURSORS = {
    32512: "arrow",
    32513: "ibeam",
    32514: "wait",
    32515: "cross",
    32516: "uparrow",
    32642: "size_nwse",
    32643: "size_nesw",
    32644: "size_we",
    32645: "size_ns",
    32646: "size_all",
    32648: "no",
    32649: "hand",
    32650: "appstarting",
    32651: "help",
}
_cursor_handles: dict[int, str] = {}


def enable_dpi_awareness() -> str:
    """Make UIA rectangles and screenshots use the same pixels. Call once, before any window exists."""
    if not IS_WINDOWS:
        return "n/a"
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return "per_monitor_v2"
    except Exception:  # noqa: BLE001, S110
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return "per_monitor"
    except Exception:  # noqa: BLE001, S110
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        return "system"
    except Exception:  # noqa: BLE001
        return "unavailable"


def dpi_scale() -> float:
    if not IS_WINDOWS:
        return 1.0
    try:
        return round(ctypes.windll.user32.GetDpiForSystem() / 96.0, 3)
    except Exception:  # noqa: BLE001
        return 1.0


def screen_size() -> tuple | None:
    if not IS_WINDOWS:
        return None
    try:
        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    except Exception:  # noqa: BLE001
        return None


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("hCursor", ctypes.c_void_p),
        ("ptScreenPos", _POINT),
    ]


def cursor_shape() -> str:
    """Name of the pointer shape right now: arrow, ibeam, hand, wait, ... (``custom`` for app cursors)."""
    if not IS_WINDOWS:
        return "arrow"
    try:
        user32 = ctypes.windll.user32
        user32.LoadCursorW.restype = ctypes.c_void_p
        user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        info = _CURSORINFO()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetCursorInfo(ctypes.byref(info)):
            return "unknown"
        if not info.flags & 1:  # CURSOR_SHOWING
            return "hidden"
        if not _cursor_handles:
            for ident, name in _SYSTEM_CURSORS.items():
                handle = user32.LoadCursorW(None, ident)
                if handle:
                    _cursor_handles[int(handle)] = name
        return _cursor_handles.get(int(info.hCursor or 0), "custom")
    except Exception:  # noqa: BLE001
        return "unknown"


def process_image_name(pid: int) -> str:
    """File name of the executable that owns ``pid`` (empty when it cannot be read)."""
    if not IS_WINDOWS or not pid:
        return ""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.QueryFullProcessImageNameW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32),
        ]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(0x1000, 0, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = ctypes.c_uint32(1024)
            buffer = ctypes.create_unicode_buffer(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return os.path.basename(buffer.value)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001, S110
        pass
    return ""


_structs: tuple | None = None


def _input_structs() -> tuple:
    global _structs
    if _structs is not None:
        return _structs
    from ctypes import wintypes

    ulong_ptr = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD), ("dwExtraInfo", ulong_ptr),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ulong_ptr),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _Union(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _Union)]

    _structs = (INPUT, KEYBDINPUT)
    return _structs


def send_unicode_char(char: str) -> None:
    """Type one character as a real keystroke (KEYEVENTF_UNICODE). Works for Amharic and any script,
    needs no clipboard and is independent of the keyboard layout."""
    if not IS_WINDOWS:
        raise PlatformError("Unicode key events need Windows.")
    input_cls, keybd_cls = _input_structs()
    user32 = ctypes.windll.user32
    data = char.encode("utf-16-le")
    for offset in range(0, len(data), 2):  # astral characters become two UTF-16 units
        code = int.from_bytes(data[offset:offset + 2], "little")
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            event = input_cls(type=INPUT_KEYBOARD)
            event.ki = keybd_cls(0, code, flags, 0, 0)
            if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(input_cls)) != 1:
                raise OSError(f"SendInput rejected the character {char!r}")


def show_window(hwnd: int, command: int = 9) -> None:
    """ShowWindow(hwnd, SW_RESTORE=9). Only used by explicit window-recovery fallbacks."""
    if IS_WINDOWS and hwnd:
        ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), command)


def window_state(hwnd: int) -> str:
    """Return 'minimized', 'maximized', 'normal', or 'unknown' for a Win32 window handle."""
    if not IS_WINDOWS or not hwnd:
        return "unknown"
    try:
        user32 = ctypes.windll.user32
        if user32.IsIconic(ctypes.c_void_p(hwnd)):
            return "minimized"
        if user32.IsZoomed(ctypes.c_void_p(hwnd)):
            return "maximized"
        return "normal"
    except Exception:  # noqa: BLE001
        return "unknown"


def open_windows_summary(limit: int = 25) -> list[dict[str, str]]:
    """Return a concise list of visible titled top-level windows with their min/max/normal state."""
    windows: list[dict[str, str]] = []
    for hwnd, class_name, title, _pid in top_level_windows():
        clean_title = title.strip()
        if not clean_title:
            continue
        windows.append({
            "title": clean_title,
            "class": class_name,
            "state": window_state(hwnd),
        })
        if len(windows) >= limit:
            break
    return windows


def top_level_windows() -> list[tuple[int, str, str, int]]:
    """Return visible top-level windows using Win32 enumeration, without walking the full UIA desktop tree."""
    if not IS_WINDOWS:
        return []
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    rows: list[tuple[int, str, str, int]] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    def visit(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        title_len = int(user32.GetWindowTextLengthW(hwnd))
        title_buf = ctypes.create_unicode_buffer(max(1, title_len + 1))
        user32.GetWindowTextW(hwnd, title_buf, len(title_buf))
        class_buf = ctypes.create_unicode_buffer(512)
        user32.GetClassNameW(hwnd, class_buf, len(class_buf))
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        rows.append((int(hwnd), class_buf.value, title_buf.value, int(pid.value)))
        return True

    callback = callback_type(visit)
    user32.EnumWindows(callback, 0)
    return rows


def environment_info() -> dict[str, Any]:
    """Facts worth storing next to a dataset: they explain coordinate and name differences."""
    info: dict[str, Any] = {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "dpi_scale": dpi_scale(),
        "screen_size": screen_size(),
    }
    if IS_WINDOWS:
        try:
            info["windows_build"] = sys.getwindowsversion().build  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001, S110
            pass
    return info
