"""Out-of-band interrupt and kill-switch control plane.

Decoupled from model RTT using a monotonic `cancel_epoch` counter so the agent
can pre-empt queued or in-flight actions immediately on:
- mouse override (delta > deadzone px, ignoring synthetic agent events)
- double-Esc kill switch (two Esc presses within <= 1000 ms)
- raw-audio / VAD barge-in interrupt
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class InterruptEvent:
    """Immutable record of an out-of-band user interruption."""

    epoch: int
    kind: str  # "mouse_override" | "double_esc" | "audio_barge_in" | "stop_button"
    timestamp_ms: float


class ControlPlane:
    """Thread-safe out-of-band `cancel_epoch` control plane."""

    def __init__(
        self,
        *,
        mouse_deadzone_px: int = 4,
        double_esc_window_ms: float = 1000.0,
    ) -> None:
        self._lock = threading.Lock()
        self._cancel_epoch = 0
        self.mouse_deadzone_px = max(0, mouse_deadzone_px)
        self.double_esc_window_ms = max(0.0, double_esc_window_ms)
        self._last_esc_time_ms: float | None = None
        self._last_event: InterruptEvent | None = None
        self.audio_barge_in_queue: list[float] = []

    @staticmethod
    def _now_ms() -> float:
        return time.monotonic() * 1000.0

    def snapshot_epoch(self) -> int:
        with self._lock:
            return self._cancel_epoch

    def is_cancelled_since(self, epoch: int) -> bool:
        with self._lock:
            return self._cancel_epoch > epoch

    @property
    def last_event(self) -> InterruptEvent | None:
        with self._lock:
            return self._last_event

    def trigger_mouse_override(
        self,
        delta_px: int,
        *,
        synthetic: bool = False,
        timestamp_ms: float | None = None,
    ) -> bool:
        """Cancel on physical pointer movement exceeding the deadzone."""
        if synthetic or abs(delta_px) <= self.mouse_deadzone_px:
            return False
        ts = self._now_ms() if timestamp_ms is None else timestamp_ms
        with self._lock:
            self._cancel_epoch += 1
            self._last_event = InterruptEvent(
                epoch=self._cancel_epoch,
                kind="mouse_override",
                timestamp_ms=ts,
            )
            return True

    def trigger_esc_key(self, *, timestamp_ms: float | None = None) -> bool:
        """Cancel when two Esc presses occur within `double_esc_window_ms`."""
        ts = self._now_ms() if timestamp_ms is None else timestamp_ms
        with self._lock:
            if (
                self._last_esc_time_ms is not None
                and 0.0 <= (ts - self._last_esc_time_ms) <= self.double_esc_window_ms
            ):
                self._cancel_epoch += 1
                self._last_event = InterruptEvent(
                    epoch=self._cancel_epoch,
                    kind="double_esc",
                    timestamp_ms=ts,
                )
                self._last_esc_time_ms = None
                return True
            self._last_esc_time_ms = ts
            return False

    def trigger_audio_barge_in(self, *, timestamp_ms: float | None = None) -> bool:
        """Cancel immediately on raw-audio / VAD barge-in activity."""
        ts = self._now_ms() if timestamp_ms is None else timestamp_ms
        with self._lock:
            self.audio_barge_in_queue.append(ts)
            self._cancel_epoch += 1
            self._last_event = InterruptEvent(
                epoch=self._cancel_epoch,
                kind="audio_barge_in",
                timestamp_ms=ts,
            )
            return True

    def trigger_stop_button(self, *, timestamp_ms: float | None = None) -> bool:
        """Explicit on-screen Stop button fallback (e.g. when focus is in a text field)."""
        ts = self._now_ms() if timestamp_ms is None else timestamp_ms
        with self._lock:
            self._cancel_epoch += 1
            self._last_event = InterruptEvent(
                epoch=self._cancel_epoch,
                kind="stop_button",
                timestamp_ms=ts,
            )
            return True
