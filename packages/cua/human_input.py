"""Mouse and keyboard input for a Windows desktop session.

Text is emitted as Unicode keyboard events one character at a time. This module
does not use the clipboard or paste operations.
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from typing import Any


_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004


class _KeybdInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    # INPUT contains a union whose largest member is MOUSEINPUT. Including it
    # gives SendInput the correct cbSize on both 32-bit and 64-bit Windows.
    _fields_ = [("mi", _MouseInput), ("ki", _KeybdInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


class HumanInput:
    """Send visible mouse and keyboard input to the active Windows app."""

    def __init__(self, typing_interval: float = 0.035, mouse_duration: float = 0.25,
                 stop_check: Any = None):
        if os.name != "nt":
            raise OSError("PowerPoint UI input is supported on Windows only.")

        try:
            import pyautogui
        except ImportError as exc:
            raise RuntimeError("Install pyautogui with: pip install pyautogui") from exc

        self._pyautogui = pyautogui
        self._pyautogui.FAILSAFE = True
        self._pyautogui.PAUSE = 0.0
        self.typing_interval = max(0.0, typing_interval)
        self.stop_check = stop_check
        self.mouse_duration = max(0.0, mouse_duration)
        self.last_move_path: list[dict[str, float | int]] = []
        self.last_input_events: list[dict[str, str | float | list[str]]] = []
        self.last_pointer_events: list[dict[str, str | float | int]] = []
        self._send_input = ctypes.windll.user32.SendInput
        self._send_input.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
        self._send_input.restype = wintypes.UINT

    def move_to(self, x: int, y: int, duration: float | None = None) -> None:
        if self.stop_check is not None:
            self.stop_check()
        target_x, target_y = int(x), int(y)
        travel_time = self.mouse_duration if duration is None else max(0.0, duration)
        current = self._pyautogui.position()
        start_x, start_y = int(current.x), int(current.y)
        distance = max(abs(target_x - start_x), abs(target_y - start_y))
        steps = 1 if travel_time == 0 else max(2, min(80, int(max(travel_time * 40, distance / 30))))

        for index in range(1, steps + 1):
            fraction = index / steps
            eased = 2 * fraction * fraction if fraction < 0.5 else 1 - ((-2 * fraction + 2) ** 2) / 2
            point_x = round(start_x + (target_x - start_x) * eased)
            point_y = round(start_y + (target_y - start_y) * eased)
            if self.stop_check is not None:
                self.stop_check()
            self._pyautogui.moveTo(point_x, point_y, duration=0)
            self.last_move_path.append({"x": point_x, "y": point_y, "time": time.time()})
            if index < steps and travel_time:
                time.sleep(travel_time / steps)

    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        self.move_to(x, y)
        self.last_pointer_events.append(
            {"type": "click", "button": button, "count": max(1, int(count)), "time": time.time()}
        )
        self._pyautogui.click(clicks=max(1, int(count)), button=button)

    def drag(self, start: tuple[int, int], end: tuple[int, int], duration: float = 0.5) -> None:
        self.move_to(*start)
        self.last_pointer_events.append(
            {"type": "mouse_down", "button": "left", "time": time.time()}
        )
        self._pyautogui.mouseDown()
        try:
            self.move_to(int(end[0]), int(end[1]), duration=max(0.0, duration))
        finally:
            self._pyautogui.mouseUp()
            self.last_pointer_events.append(
                {"type": "mouse_up", "button": "left", "time": time.time()}
            )

    def scroll(self, amount: int, x: int | None = None, y: int | None = None) -> None:
        if x is None or y is None:
            self.last_pointer_events.append(
                {"type": "scroll", "amount": int(amount), "time": time.time()}
            )
            self._pyautogui.scroll(int(amount))
        else:
            self.move_to(int(x), int(y))
            self.last_pointer_events.append(
                {"type": "scroll", "amount": int(amount), "time": time.time()}
            )
            self._pyautogui.scroll(int(amount))

    def press(self, key: str) -> None:
        self.last_input_events.append({"type": "key", "key": key, "time": time.time()})
        self._pyautogui.press(key)

    def type_text(self, text: str, interval: float | None = None) -> None:
        """Type text through Unicode keyboard events, without clipboard paste."""
        delay = self.typing_interval if interval is None else max(0.0, interval)
        normalized = str(text).replace("\r\n", "\n").replace("\r", "\n")

        for char in normalized:
            if self.stop_check is not None:
                self.stop_check()
            if char == "\n":
                self.last_input_events.append({"type": "text_key", "value": char, "time": time.time()})
                self.press("enter")
            elif char == "\t":
                self.last_input_events.append({"type": "text_key", "value": char, "time": time.time()})
                self.press("tab")
            else:
                self.last_input_events.append({"type": "character", "value": char, "time": time.time()})
                # Windows consumes UTF-16 code units for KEYEVENTF_UNICODE.
                encoded = char.encode("utf-16-le", errors="surrogatepass")
                for offset in range(0, len(encoded), 2):
                    unit = int.from_bytes(encoded[offset : offset + 2], "little")
                    self._unicode_key(unit, key_up=False)
                    self._unicode_key(unit, key_up=True)
                    if delay:
                        time.sleep(delay)

    def _unicode_key(self, code_unit: int, key_up: bool) -> None:
        flags = _KEYEVENTF_UNICODE | (_KEYEVENTF_KEYUP if key_up else 0)
        packet = _Input(
            type=_INPUT_KEYBOARD,
            union=_InputUnion(
                ki=_KeybdInput(wVk=0, wScan=code_unit, dwFlags=flags, time=0, dwExtraInfo=0)
            ),
        )
        sent = self._send_input(1, ctypes.byref(packet), ctypes.sizeof(_Input))
        if sent != 1:
            raise ctypes.WinError()
