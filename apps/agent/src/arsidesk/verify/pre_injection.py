"""Closed-loop pre-injection verifier and livelock guard (Skydive-beta).

Runs immediately before OS injection to prevent stale clicks, modal races, and
retry storms:
1. Pre-empts immediately if `cancel_epoch` advanced.
2. Ignores non-overlapping transient toasts; aborts only on focus-stealing
   blocking overlays or overlays intersecting the target bounding box.
3. Aborts if the live target moved, disappeared, or its region hash drifted.
4. Bounds replan retries per logical step with exponential settle backoff.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """Axis-aligned screen rectangle."""

    x: int
    y: int
    w: int
    h: int

    def intersects(self, other: Rect) -> bool:
        return not (
            self.x + self.w <= other.x
            or other.x + other.w <= self.x
            or self.y + self.h <= other.y
            or other.y + other.h <= self.y
        )


@dataclass(frozen=True)
class OverlayRegion:
    """Active modal, dialog, or transient toast overlay."""

    overlay_id: str
    bbox: Rect
    blocking: bool = False


@dataclass(frozen=True)
class PreconditionToken:
    """State snapshot captured when the model planned an action."""

    plan_frame_seq: int
    target_id: str
    target_bbox: Rect
    target_bbox_hash: bytes
    ui_epoch: int
    modal_epoch: int
    cancel_epoch: int


@dataclass(frozen=True)
class PreInjectionResult:
    """Decision returned immediately before OS input injection."""

    ok: bool
    status: str  # "OK" | "ABORTED_INTERRUPTED" | "ABORTED_MODAL_RACE" | "ABORTED_STALE_TARGET" | "ABORTED_LIVELOCK_GUARD"
    reason: str = ""
    overlay_id: str | None = None
    backoff_ms: float = 0.0


def find_occluding_overlay(
    overlays: list[OverlayRegion],
    target_bbox: Rect,
) -> OverlayRegion | None:
    """Return the first overlay that blocks input or physically overlaps `target_bbox`."""
    for ov in overlays:
        if ov.blocking or ov.bbox.intersects(target_bbox):
            return ov
    return None


class LivelockGuard:
    """Per-step retry limiter with capped exponential settle backoff."""

    def __init__(
        self,
        *,
        max_retries: int = 3,
        base_backoff_ms: float = 50.0,
        max_backoff_ms: float = 200.0,
    ) -> None:
        self.max_retries = max(0, max_retries)
        self.base_backoff_ms = max(0.0, base_backoff_ms)
        self.max_backoff_ms = max(self.base_backoff_ms, max_backoff_ms)
        self._counts: dict[str, int] = {}

    def record_abort(self, step_key: str) -> tuple[bool, float]:
        """Record an abort for `step_key`. Returns `(escalate_to_user, backoff_ms)`."""
        retries = self._counts.get(step_key, 0) + 1
        self._counts[step_key] = retries
        if retries > self.max_retries:
            return True, 0.0
        backoff = min(self.base_backoff_ms * (2 ** (retries - 1)), self.max_backoff_ms)
        return False, backoff

    def reset(self, step_key: str) -> None:
        self._counts.pop(step_key, None)


def verify_pre_injection(
    token: PreconditionToken,
    *,
    live_cancel_epoch: int,
    live_target_bbox: Rect | None,
    live_target_hash: bytes | None,
    active_overlays: list[OverlayRegion] | None = None,
    livelock_guard: LivelockGuard | None = None,
    step_key: str | None = None,
) -> PreInjectionResult:
    """Verify live screen state against a planned action's precondition token."""
    if live_cancel_epoch > token.cancel_epoch:
        return PreInjectionResult(
            ok=False,
            status="ABORTED_INTERRUPTED",
            reason="Out-of-band cancel_epoch advanced before injection.",
        )

    occluder = find_occluding_overlay(active_overlays or [], token.target_bbox)
    if occluder is not None:
        return _abort_or_escalate(
            status="ABORTED_MODAL_RACE",
            reason=f"Target occluded by overlay '{occluder.overlay_id}'.",
            overlay_id=occluder.overlay_id,
            livelock_guard=livelock_guard,
            step_key=step_key or token.target_id,
        )

    if (
        live_target_bbox is None
        or live_target_bbox != token.target_bbox
        or live_target_hash != token.target_bbox_hash
    ):
        return _abort_or_escalate(
            status="ABORTED_STALE_TARGET",
            reason="Target moved, disappeared, or visual hash drifted before injection.",
            livelock_guard=livelock_guard,
            step_key=step_key or token.target_id,
        )

    if livelock_guard is not None:
        livelock_guard.reset(step_key or token.target_id)
    return PreInjectionResult(ok=True, status="OK")


def _abort_or_escalate(
    *,
    status: str,
    reason: str,
    overlay_id: str | None = None,
    livelock_guard: LivelockGuard | None = None,
    step_key: str = "",
) -> PreInjectionResult:
    if livelock_guard is None:
        return PreInjectionResult(ok=False, status=status, reason=reason, overlay_id=overlay_id)
    escalate, backoff_ms = livelock_guard.record_abort(step_key)
    if escalate:
        return PreInjectionResult(
            ok=False,
            status="ABORTED_LIVELOCK_GUARD",
            reason=f"{reason} Exceeded retry limit; escalating to user control.",
            overlay_id=overlay_id,
        )
    return PreInjectionResult(
        ok=False,
        status=status,
        reason=reason,
        overlay_id=overlay_id,
        backoff_ms=backoff_ms,
    )
