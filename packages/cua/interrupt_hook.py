"""Out-of-band Windows physical mouse-override and double-Esc listener (Skydive-beta).

Detects physical user interrupts independent of model RTT:
- mouse override: pointer delta > `mouse_deadzone_px`, skipping synthetic windows
- double-Esc kill switch: two Esc key-down edges within <= `double_esc_window_ms`

Uses Python stdlib (`ctypes` on Windows) only. Pure sample processors can be
tested deterministically without live OS input.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable


class InterruptDetector:
    """Pure state machine for mouse-override and double-Esc detection."""

    def __init__(
        self,
        *,
        mouse_deadzone_px: int = 4,
        double_esc_window_ms: float = 1000.0,
        on_mouse_override: Callable[[int], None] | None = None,
        on_double_esc: Callable[[], None] | None = None,
    ) -> None:
        self.mouse_deadzone_px = max(0, mouse_deadzone_px)
        self.double_esc_window_ms = max(0.0, double_esc_window_ms)
        self.on_mouse_override = on_mouse_override
        self.on_double_esc = on_double_esc

        self._lock = threading.Lock()
        self._last_pos: tuple[int, int] | None = None
        self._synthetic_until_ms: float = -1.0
        self._esc_was_down = False
        self._last_esc_down_ms: float | None = None

    def mark_synthetic(self, duration_ms: float = 150.0, *, now_ms: float | None = None) -> None:
        """Suppress mouse-override triggers while the agent injects synthetic input."""
        ts = time.monotonic() * 1000.0 if now_ms is None else now_ms
        with self._lock:
            self._synthetic_until_ms = max(self._synthetic_until_ms, ts + max(0.0, duration_ms))
            self._last_pos = None

    def process_cursor_sample(self, x: int, y: int, *, now_ms: float | None = None) -> bool:
        """Process a cursor coordinate sample. Returns True if override triggered."""
        ts = time.monotonic() * 1000.0 if now_ms is None else now_ms
        fire_delta: int | None = None
        with self._lock:
            if ts <= self._synthetic_until_ms:
                self._last_pos = (x, y)
                return False
            if self._last_pos is None:
                self._last_pos = (x, y)
                return False
            dx = abs(x - self._last_pos[0])
            dy = abs(y - self._last_pos[1])
            self._last_pos = (x, y)
            delta = max(dx, dy)
            if delta > self.mouse_deadzone_px:
                fire_delta = delta
        if fire_delta is not None:
            if self.on_mouse_override is not None:
                self.on_mouse_override(fire_delta)
            return True
        return False

    def process_esc_sample(self, is_down: bool, *, now_ms: float | None = None) -> bool:
        """Process a raw Esc key state sample. Returns True on double-Esc."""
        ts = time.monotonic() * 1000.0 if now_ms is None else now_ms
        triggered = False
        with self._lock:
            rising_edge = is_down and not self._esc_was_down
            self._esc_was_down = is_down
            if rising_edge:
                if (
                    self._last_esc_down_ms is not None
                    and 0.0 <= (ts - self._last_esc_down_ms) <= self.double_esc_window_ms
                ):
                    triggered = True
                    self._last_esc_down_ms = None
                else:
                    self._last_esc_down_ms = ts
        if triggered and self.on_double_esc is not None:
            self.on_double_esc()
        return triggered


class WindowsInterruptHook:
    """Background polling hook reading live Windows cursor position and Esc state."""

    _VK_ESCAPE = 0x1B

    def __init__(
        self,
        detector: InterruptDetector,
        *,
        poll_interval_s: float = 0.015,
    ) -> None:
        self.detector = detector
        self.poll_interval_s = max(0.005, poll_interval_s)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        """Start the background listener on Windows. Returns False on non-Windows OS."""
        if os.name != "nt":
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="arsidesk-interrupt-hook", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _run_loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        class _POINT(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

        user32 = ctypes.windll.user32
        user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
        user32.GetCursorPos.restype = wintypes.BOOL
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short

        pt = _POINT()
        while not self._stop.is_set():
            now_ms = time.monotonic() * 1000.0
            if user32.GetCursorPos(ctypes.byref(pt)):
                self.detector.process_cursor_sample(int(pt.x), int(pt.y), now_ms=now_ms)
            esc_down = bool(user32.GetAsyncKeyState(self._VK_ESCAPE) & 0x8000)
            self.detector.process_esc_sample(esc_down, now_ms=now_ms)
            self._stop.wait(self.poll_interval_s)
