"""Experimental Gemini Live API video-stream loop for ArsiDesk.

Replaces the discrete observe-then-plan step loop on an experimental branch
by streaming JPEG desktop frames continuously to `gemini-4-live` over the
Live API (`v1beta` WebSocket). Every proposed action emitted as a tool call
still passes through ArsiDesk's mandatory safety gate:
    classify_action -> PolicyEngine -> approval_callback -> execute -> verify -> trace

The original step-by-step `ArsiDeskGraph` in `loop.py` is kept intact so
switching back is immediate.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import os
from collections.abc import Callable
from typing import Any

from arsidesk.agent.schemas import (
    PolicyDecision,
    ProposedAction,
)
from arsidesk.classifier.predict import classify_action
from arsidesk.executor.executor import ActionExecutor
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.policy.kill_switch import ControlPlane
from arsidesk.policy.rejection import RejectionStore
from arsidesk.trace.recorder import build_trace_event
from arsidesk.verify.checker import verify_execution
from arsidesk.verify.pre_injection import (
    LivelockGuard,
    OverlayRegion,
    PreconditionToken,
    Rect,
    verify_pre_injection,
)

PreInjectionSnapshotFn = Callable[
    [ProposedAction],
    tuple[PreconditionToken, Rect | None, bytes | None, list[OverlayRegion]] | None,
]
DeltaGateFn = Callable[[bytes], bool]

ApprovalCallback = Callable[[ProposedAction, PolicyDecision], bool]
StepCallback = Callable[[str, dict[str, Any]], None]
FrameCapture = Callable[[], bytes]

logger = logging.getLogger(__name__)

DEFAULT_LIVE_MODEL = "gemini-4-live"

PROPOSE_ACTION_DECLARATION: dict[str, Any] = {
    "name": "propose_action",
    "description": (
        "Propose ONE Windows GUI action for ArsiDesk to classify, check against "
        "policy, optionally request user approval, execute, and verify. "
        "Always write reason/expected_outcome in English. "
        "Common operations: "
        "open_app (parameters: {app: 'telegram'|'notepad'|'excel'|'word'|...}), "
        "click (target: exact visible UI element NAME like 'Search' or 'Send' — NEVER coordinate strings like '156, 38'!), "
        "type (parameters: {value: 'text to type'}), "
        "press_key (parameters: {key: 'enter'|'tab'|'escape'|...}), "
        "hotkey (parameters: {key: 'ctrl+l'|'ctrl+f'|'ctrl+k'|...}), "
        "scroll (parameters: {amount: -3|3}), "
        "wait (parameters: {seconds: 1.0}), "
        "checkpoint (when done=true). "
        "NEVER call open_app twice for the same app. Prefer hotkeys/element names "
        "over clicking coordinates. Set done=true when the user's task is complete."
    ),
    "behavior": "BLOCKING",
    "parameters": {
        "type": "object",
        "properties": {
            "app": {"type": "string"},
            "operation": {"type": "string"},
            "target": {"type": "string"},
            "parameters": {"type": "object"},
            "reason": {"type": "string"},
            "expected_outcome": {"type": "string"},
            "source_path": {"type": "string"},
            "destination_path": {"type": "string"},
            "recipient": {"type": "string"},
            "file_path": {"type": "string"},
            "done": {"type": "boolean"},
        },
        "required": ["app", "operation", "reason", "done"],
    },
}


PROPOSE_STEPS_DECLARATION: dict[str, Any] = {
    "name": "propose_steps",
    "description": (
        "FAST BATCH execution: propose 1 to 6 sequential Windows GUI actions to "
        "execute back-to-back without waiting between steps (e.g. "
        "[press_key tab, type 'Title', press_key tab, type 'Subtitle']). "
        "Every step is still checked by ArsiDesk's policy engine; execution stops "
        "immediately if a step is blocked, rejected, or fails."
    ),
    "behavior": "BLOCKING",
    "parameters": {
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "items": PROPOSE_ACTION_DECLARATION["parameters"],
            },
        },
        "required": ["steps"],
    },
}


def _encode_rgb_png(rgb_bytes: bytes, width: int, height: int) -> bytes:
    """Encode raw RGB24 bytes into a valid PNG using Python stdlib only."""
    import struct
    import zlib

    row_bytes = width * 3
    raw = bytearray((row_bytes + 1) * height)
    for y in range(height):
        src = y * row_bytes
        dst = y * (row_bytes + 1)
        raw[dst] = 0  # filter type None
        raw[dst + 1 : dst + 1 + row_bytes] = rgb_bytes[src : src + row_bytes]

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=3)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _capture_windows_gdi_png(max_width: int = 1280) -> bytes:
    """Fast, zero-dependency Windows screen capture via ctypes GDI BitBlt -> PNG."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32

    # Explicitly declare 64-bit-safe handle signatures to avoid ctypes OverflowError.
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.BitBlt.argtypes = [
        wintypes.HDC,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HDC,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.DWORD,
    ]
    gdi32.BitBlt.restype = wintypes.BOOL
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL

    try:
        user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass

    width = int(user32.GetSystemMetrics(0))
    height = int(user32.GetSystemMetrics(1))
    if width <= 0 or height <= 0:
        raise RuntimeError(f"Invalid screen dimensions: {width}x{height}")

    hdc_screen = user32.GetDC(None)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, width, height)
    old_obj = gdi32.SelectObject(hdc_mem, hbmp)

    SRCCOPY = 0x00CC0020
    CAPTUREBLT = 0x40000000

    try:
        ok = gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_screen, 0, 0, SRCCOPY | CAPTUREBLT)
        if not ok:
            raise RuntimeError("GDI BitBlt screen capture failed.")

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD),
                ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = width
        bmi.biHeight = -height  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        buf_size = width * height * 4
        bgra = ctypes.create_string_buffer(buf_size)
        gdi32.GetDIBits.argtypes = [
            wintypes.HDC,
            wintypes.HBITMAP,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.UINT,
        ]
        gdi32.GetDIBits.restype = ctypes.c_int
        lines = gdi32.GetDIBits(hdc_mem, hbmp, 0, height, bgra, ctypes.byref(bmi), 0)
        if lines != height:
            raise RuntimeError(f"GDI GetDIBits returned {lines} lines, expected {height}.")
    finally:
        gdi32.SelectObject(hdc_mem, old_obj)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)

    raw_bgra = bgra.raw
    step = 2 if width > max_width else 1
    out_w = width // step
    out_h = height // step

    if step == 1:
        rgb = bytearray(width * height * 3)
        rgb[0::3] = raw_bgra[2::4]
        rgb[1::3] = raw_bgra[1::4]
        rgb[2::3] = raw_bgra[0::4]
    else:
        rgb = bytearray(out_w * out_h * 3)
        row_stride = width * 4
        out_row = out_w * 3
        for y in range(out_h):
            src_row = y * step * row_stride
            dst_row = y * out_row
            row_slice = raw_bgra[src_row : src_row + out_w * step * 4]
            rgb[dst_row : dst_row + out_row : 3] = row_slice[2 :: 4 * step]
            rgb[dst_row + 1 : dst_row + out_row : 3] = row_slice[1 :: 4 * step]
            rgb[dst_row + 2 : dst_row + out_row : 3] = row_slice[0 :: 4 * step]

    return _encode_rgb_png(bytes(rgb), out_w, out_h)


def capture_screen_frame(quality: int = 60, max_width: int = 1280) -> tuple[bytes, str]:
    """Capture the current screen and return (image_bytes, mime_type)."""
    # 1. Fastest option when Pillow is installed (JPEG, bypasses pyscreeze).
    try:
        from PIL import Image, ImageGrab

        img = ImageGrab.grab()
        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        img.convert("RGB").save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue(), "image/jpeg"
    except ImportError:
        pass

    # 2. Zero-dependency Windows GDI capture -> PNG (no PowerShell, no Pillow).
    if os.name == "nt":
        return _capture_windows_gdi_png(max_width=max_width), "image/png"

    raise RuntimeError(
        "Pillow (PIL.ImageGrab) is required for screen capture on non-Windows "
        "platforms in LiveVideoAgentLoop; pass a custom frame_capture callable instead."
    )


def capture_screen_jpeg(quality: int = 60, max_width: int = 1280) -> bytes:
    """Backwards-compatible wrapper returning raw frame bytes."""
    data, _mime = capture_screen_frame(quality=quality, max_width=max_width)
    return data


def _extract_app_name(action: ProposedAction) -> str:
    params = action.parameters or {}
    target_str = (
        action.target.get("name", "")
        if isinstance(action.target, dict)
        else str(action.target or "")
    )
    return str(
        params.get("app")
        or params.get("app_name")
        or params.get("name")
        or target_str
        or action.app
        or ""
    ).strip().casefold()


def _live_log(message: str) -> None:
    """Log live loop progress to stderr so Electron's [arsidesk-agent] console shows it."""
    import sys

    logger.info("%s", message)
    print(f"[live] {message}", file=sys.stderr, flush=True)


def _summarize_ui_context(executor: ActionExecutor) -> str:
    """Return a compact, screenshot-free Windows UIA summary (window, focus, top elements)."""
    try:
        obs = executor.observe(app=None, light=True, include_screenshot=False)
    except Exception:  # noqa: BLE001
        return ""
    payload = obs.get("structuredContent", obs) if isinstance(obs, dict) else {}
    current = payload.get("current_state", payload) if isinstance(payload, dict) else {}
    ui = current.get("ui", {}) if isinstance(current, dict) else {}
    if not isinstance(ui, dict):
        return ""
    win = ui.get("window") or {}
    win_title = str(win.get("title") or win.get("name") or "").strip()
    foc = ui.get("focused") or {}
    foc_name = str(foc.get("name") or "").strip()
    foc_type = str(foc.get("control_type") or "").strip()
    names: list[str] = []
    seen: set[str] = set()
    for elem in ui.get("elements") or []:
        if not isinstance(elem, dict):
            continue
        name = str(elem.get("name") or "").strip()
        if not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        names.append(name[:40])
        if len(names) >= 15:
            break
    parts: list[str] = []
    if win_title:
        parts.append(f"window={win_title!r}")
    if foc_name or foc_type:
        parts.append(f"focused={foc_name!r}({foc_type})")
    if names:
        parts.append(f"ui_names={names}")
    return " | ".join(parts)


def _format_short_term_summary(
    instruction: str,
    recent_history: list[dict[str, Any]],
    opened_apps: set[str],
) -> str:
    lines = [f"Task: {instruction}"]
    if opened_apps:
        lines.append(f"Already opened apps (do NOT reopen): {', '.join(sorted(opened_apps))}")
    if recent_history:
        lines.append("Completed steps so far (do NOT repeat):")
        for item in recent_history[-8:]:
            lines.append(
                f"  - Step {item['step']}: {item['app']}.{item['operation']} "
                f"-> {item['outcome']} ({item.get('details', '')})"
            )
        lines.append("Continue from the next unfinished step.")
    return "\n".join(lines)


def _default_live_client() -> Any:
    """Create a google-genai client pinned to v1beta (required by Live API)."""
    from google import genai

    return genai.Client(http_options={"api_version": "v1beta"})


class LiveVideoAgentLoop:
    """Streams live desktop frames to Gemini Live and gates every tool call through policy."""

    def __init__(
        self,
        *,
        executor: ActionExecutor,
        policy_engine: PolicyEngine | None = None,
        approval_callback: ApprovalCallback | None = None,
        on_step: StepCallback | None = None,
        pause_check: Callable[[], None] | None = None,
        frame_capture: FrameCapture | None = None,
        frame_interval_s: float = 0.5,
        model: str | None = None,
        max_iterations: int = 250,
        client: Any | None = None,
        system_instruction: str = "",
        response_modalities: list[str] | None = None,
        control_plane: ControlPlane | None = None,
        delta_gate: DeltaGateFn | None = None,
        keyframe_interval_s: float = 2.0,
        pre_injection_snapshot: PreInjectionSnapshotFn | None = None,
        livelock_guard: LivelockGuard | None = None,
    ) -> None:
        self.executor = executor
        self.policy_engine = policy_engine or PolicyEngine()
        self.control_plane = control_plane or ControlPlane()
        self.delta_gate = delta_gate
        self.keyframe_interval_s = max(0.25, keyframe_interval_s)
        self.pre_injection_snapshot = pre_injection_snapshot
        self.livelock_guard = livelock_guard or LivelockGuard()
        self.approval_callback = approval_callback
        self.on_step = on_step
        self.pause_check = pause_check
        self.frame_capture = frame_capture or capture_screen_jpeg
        self.frame_interval_s = max(0.1, frame_interval_s)
        self.model = model or os.getenv("ARSIDESK_GEMINI_LIVE_MODEL", DEFAULT_LIVE_MODEL)
        self.max_iterations = max(1, max_iterations)
        self._client = client
        self.system_instruction = system_instruction or (
            "You are ArsiDesk's fast live Windows desktop agent. "
            "Always think, speak, and respond in English only. "
            "Use `propose_steps` to batch 2-6 obvious actions in ONE call "
            "(for example: open_app -> wait -> press_key -> type -> press_key -> type) "
            "so execution feels smooth and fast instead of one slow step at a time. "
            "Rules: "
            "1) Always use English for all speech, transcripts, reasons, and text. "
            "2) Call `open_app` at most ONCE per app — never reopen it. "
            "3) For `click`, pass exact visible UI element NAMES (from `ui_names`), "
            "NEVER coordinate strings like '156, 38'. Prefer keyboard shortcuts "
            "(`hotkey` like 'ctrl+m', 'ctrl+f', 'alt+tab', `press_key` like 'tab', 'enter') and `type`. "
            "4) If a target fails with TargetNotFound, switch to `tab`/hotkeys or a name from `ui_names`. "
            "5) Never retry a blocked/rejected action. "
            "6) When the task is visibly complete, include `operation='checkpoint', done=true`."
        )
        # Default AUDIO with output_audio_transcription per Gemini 4 Live docs.
        self.response_modalities = list(response_modalities or ["AUDIO"])

    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = _default_live_client()
        return self._client

    def _emit_step(self, label: str, payload: dict[str, Any] | None = None) -> None:
        if self.pause_check is not None:
            self.pause_check()
        if self.on_step is not None:
            try:
                self.on_step(label, payload or {})
            except Exception:
                logger.debug("on_step callback raised", exc_info=True)

    def _build_connect_config(self) -> Any:
        from google.genai import types

        modalities = [
            types.Modality.AUDIO if m.upper() == "AUDIO" else types.Modality.TEXT
            for m in self.response_modalities
        ]
        cfg_kwargs: dict[str, Any] = {
            "response_modalities": modalities,
            "system_instruction": types.Content(
                parts=[types.Part(text=self.system_instruction)]
            ),
            "tools": [
                {
                    "function_declarations": [
                        PROPOSE_STEPS_DECLARATION,
                        PROPOSE_ACTION_DECLARATION,
                    ]
                }
            ],
        }
        if types.Modality.AUDIO in modalities:
            cfg_kwargs["output_audio_transcription"] = types.AudioTranscriptionConfig()
        # Omit thinking_level (minimal default) so BLOCKING tool declarations are allowed.
        return types.LiveConnectConfig(**cfg_kwargs)

    def _handle_proposed_action(
        self,
        *,
        task_id: str,
        step: int,
        action: ProposedAction,
        rejections: RejectionStore,
        authorized_scope: list[str],
        cancel_epoch_at_plan: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        """Run classify -> policy -> (approval) -> cancel check -> execute -> verify -> trace."""
        if cancel_epoch_at_plan is not None and self.control_plane.is_cancelled_since(
            cancel_epoch_at_plan
        ):
            evt = self.control_plane.last_event
            kind = evt.kind if evt is not None else "unknown"
            return (
                {
                    "ok": False,
                    "interrupted": True,
                    "reason": f"Aborted before execution by out-of-band interrupt ({kind}).",
                },
                build_trace_event(
                    task_id=task_id,
                    step=step,
                    action=action.model_dump(),
                    risk={"category": "interrupted", "risk_score": 0.0},
                    policy_decision={"decision": "deny", "reason": f"Interrupted ({kind})."},
                    verification=None,
                ),
                "interrupted",
            )

        self._emit_step(f"Classifying {action.app}.{action.operation}...")
        risk = classify_action(action)

        engine = self.policy_engine
        if authorized_scope and not engine.config.authorized_scope:
            engine = PolicyEngine(
                PolicyConfig(
                    allow_replace_delete=engine.config.allow_replace_delete,
                    require_approval_for_edit=engine.config.require_approval_for_edit,
                    authorized_scope=list(authorized_scope),
                )
            )

        self._emit_step(f"Checking policy for {action.app}.{action.operation}...")
        decision = engine.evaluate(action, risk, rejections=rejections)
        status = "planned"

        if decision.decision == "require_approval":
            approved = (
                self.approval_callback(action, decision)
                if self.approval_callback is not None
                else False
            )
            if not approved:
                rejections.record_rejection(action)
                decision = PolicyDecision(
                    decision="deny",
                    reason="Rejected by user.",
                    approval_prompt=decision.approval_prompt,
                )
                status = "rejected"
            else:
                decision = PolicyDecision(
                    decision="allow",
                    reason="Approved by user.",
                    approval_prompt=decision.approval_prompt,
                )

        if decision.decision == "deny":
            trace_event = build_trace_event(
                task_id=task_id,
                step=step,
                action=action.model_dump(),
                risk=risk.model_dump(),
                policy_decision=decision.model_dump(),
                verification=None,
            )
            return (
                {
                    "ok": False,
                    "blocked": True,
                    "decision": decision.decision,
                    "reason": decision.reason,
                },
                trace_event,
                "rejected" if status == "rejected" else "denied",
            )

        if action.done and action.operation == "checkpoint":
            trace_event = build_trace_event(
                task_id=task_id,
                step=step,
                action=action.model_dump(),
                risk=risk.model_dump(),
                policy_decision=decision.model_dump(),
                verification={"verified": True, "details": "Task marked done."},
            )
            return (
                {"ok": True, "verified": True, "done": True},
                trace_event,
                "completed",
            )

        if cancel_epoch_at_plan is not None and self.control_plane.is_cancelled_since(
            cancel_epoch_at_plan
        ):
            evt = self.control_plane.last_event
            kind = evt.kind if evt is not None else "unknown"
            return (
                {
                    "ok": False,
                    "interrupted": True,
                    "reason": f"Pre-empted before OS injection by out-of-band interrupt ({kind}).",
                },
                build_trace_event(
                    task_id=task_id,
                    step=step,
                    action=action.model_dump(),
                    risk=risk.model_dump(),
                    policy_decision={"decision": "deny", "reason": f"Interrupted ({kind})."},
                    verification=None,
                ),
                "interrupted",
            )

        if self.pre_injection_snapshot is not None:
            snapshot = self.pre_injection_snapshot(action)
            if snapshot is not None:
                token, live_bbox, live_hash, overlays = snapshot
                pre_res = verify_pre_injection(
                    token,
                    live_cancel_epoch=self.control_plane.snapshot_epoch(),
                    live_target_bbox=live_bbox,
                    live_target_hash=live_hash,
                    active_overlays=overlays,
                    livelock_guard=self.livelock_guard,
                    step_key=f"{action.app}.{action.operation}.{token.target_id}",
                )
                if not pre_res.ok:
                    escalate = pre_res.status in {
                        "ABORTED_INTERRUPTED",
                        "ABORTED_LIVELOCK_GUARD",
                    }
                    trace_event = build_trace_event(
                        task_id=task_id,
                        step=step,
                        action=action.model_dump(),
                        risk=risk.model_dump(),
                        policy_decision={
                            "decision": "deny",
                            "reason": f"{pre_res.status}: {pre_res.reason}",
                        },
                        verification=None,
                    )
                    return (
                        {
                            "ok": False,
                            "aborted": True,
                            "interrupted": escalate,
                            "status": pre_res.status,
                            "backoff_ms": pre_res.backoff_ms,
                            "reason": pre_res.reason,
                        },
                        trace_event,
                        "interrupted" if escalate else "running",
                    )

        self._emit_step(f"Executing {action.app}.{action.operation}...")
        exec_result = self.executor.execute(action, decision)

        self._emit_step(f"Verifying {action.app}.{action.operation}...")
        verification = verify_execution(action, exec_result)

        trace_event = build_trace_event(
            task_id=task_id,
            step=step,
            action=action.model_dump(),
            risk=risk.model_dump(),
            policy_decision=decision.model_dump(),
            verification=verification.model_dump(),
        )
        next_status = "completed" if action.done and verification.verified else "running"
        return (
            {
                "ok": bool(verification.verified),
                "verified": bool(verification.verified),
                "details": verification.details,
                "done": bool(action.done),
            },
            trace_event,
            next_status,
        )

    async def run(
        self,
        *,
        task_id: str,
        instruction: str,
        authorized_scope: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run a live video streaming session until done, rejected, or max_iterations."""
        from google.genai import types

        import hashlib

        scope = list(authorized_scope or [])
        rejections = RejectionStore()
        trace_events: list[dict[str, Any]] = []
        recent_history: list[dict[str, Any]] = []
        opened_apps: set[str] = set()
        failed_sigs: dict[str, int] = {}
        last_verified_sig: str | None = None
        last_frame_digest: bytes | None = None
        last_keyframe_ts = 0.0
        force_next_frame = True
        frames_sent = 0
        frames_skipped = 0
        transcripts: list[str] = []
        status = "running"
        error: str | None = None
        step = 0
        max_reconnects = 3
        reconnects = 0
        stop_event = asyncio.Event()
        start_cancel_epoch = self.control_plane.snapshot_epoch()
        config = self._build_connect_config()

        while not stop_event.is_set() and reconnects <= max_reconnects:
            reconnecting = reconnects > 0
            self._emit_step(
                "Reconnecting live video stream..."
                if reconnecting
                else "Connecting live video stream..."
            )
            try:
                async with self.client.aio.live.connect(model=self.model, config=config) as session:
                    first_frame_sent = asyncio.Event()
                    capture_failed_once = False
                    session_needs_reconnect = False

                    async def send_one_frame() -> bool:
                        nonlocal capture_failed_once, last_frame_digest, last_keyframe_ts, force_next_frame, frames_sent, frames_skipped
                        try:
                            import time

                            frame_result = await asyncio.to_thread(self.frame_capture)
                            if isinstance(frame_result, tuple):
                                frame, mime_type = frame_result
                            else:
                                frame = frame_result
                                mime_type = (
                                    "image/png"
                                    if frame.startswith(b"\x89PNG\r\n\x1a\n")
                                    else "image/jpeg"
                                )
                            now_s = time.monotonic()
                            heartbeat_due = (
                                last_keyframe_ts <= 0.0
                                or (now_s - last_keyframe_ts) >= self.keyframe_interval_s
                            )
                            digest = hashlib.blake2b(frame, digest_size=16).digest()
                            should_send = force_next_frame or heartbeat_due
                            if not should_send:
                                if self.delta_gate is not None:
                                    should_send = bool(self.delta_gate(frame))
                                else:
                                    should_send = digest != last_frame_digest
                            if not should_send:
                                frames_skipped += 1
                                return True
                            last_frame_digest = digest
                            if force_next_frame or heartbeat_due:
                                last_keyframe_ts = now_s
                            force_next_frame = False
                            await session.send_realtime_input(
                                video=types.Blob(data=frame, mime_type=mime_type)
                            )
                            frames_sent += 1
                            if not first_frame_sent.is_set():
                                _live_log(
                                    f"frame #{frames_sent} sent (first, {len(frame)} bytes, {mime_type})"
                                )
                                first_frame_sent.set()
                            else:
                                _live_log(
                                    f"frame #{frames_sent} sent (state-change, {len(frame)} bytes, {mime_type})"
                                )
                            return True
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:  # noqa: BLE001
                            if not capture_failed_once:
                                logger.warning("Live frame capture/send failed: %s", exc)
                                capture_failed_once = True
                            else:
                                logger.debug("Live frame capture/send failed again: %s", exc)
                            first_frame_sent.set()
                            return False

                    async def stream_frames() -> None:
                        while not stop_event.is_set() and not session_needs_reconnect:
                            ok = await send_one_frame()
                            wait_s = (
                                self.frame_interval_s
                                if ok
                                else max(5.0, self.frame_interval_s)
                            )
                            try:
                                await asyncio.wait_for(stop_event.wait(), timeout=wait_s)
                            except TimeoutError:
                                continue

                    streamer = asyncio.create_task(stream_frames())
                    try:
                        # Wait briefly for the first frame so the prompt has visual context.
                        with contextlib.suppress(TimeoutError):
                            await asyncio.wait_for(first_frame_sent.wait(), timeout=5.0)
                        prompt = (
                            _format_short_term_summary(instruction, recent_history, opened_apps)
                            if reconnecting
                            else instruction
                        )
                        try:
                            ui_ctx = await asyncio.wait_for(
                                asyncio.to_thread(_summarize_ui_context, self.executor),
                                timeout=3.0,
                            )
                            if ui_ctx:
                                prompt = f"{prompt}\nCURRENT_UI | {ui_ctx}"
                                _live_log(f"initial UI context: {ui_ctx}")
                        except Exception:  # noqa: BLE001
                            pass
                        self._emit_step(
                            f"Live stream active (step {step}/{self.max_iterations}) — awaiting action..."
                        )
                        await session.send_realtime_input(text=prompt)

                        while not stop_event.is_set() and not session_needs_reconnect:
                            async for msg in session.receive():
                                if getattr(msg, "go_away", None) is not None:
                                    logger.info(
                                        "Live API GoAway received at step %d; reconnecting with history.",
                                        step,
                                    )
                                    session_needs_reconnect = True
                                    break

                                sc = getattr(msg, "server_content", None)
                                if sc and getattr(sc, "output_transcription", None):
                                    text = getattr(sc.output_transcription, "text", None)
                                    if text:
                                        transcripts.append(text)
                                        logger.info("[live] %s", text)
                                        self._emit_step(f"Live: {text[:120]}")

                                tool_call = getattr(msg, "tool_call", None)
                                function_calls = getattr(tool_call, "function_calls", None) or []
                                if not function_calls:
                                    continue

                                responses: list[Any] = []
                                for fc in function_calls:
                                    fc_name = getattr(fc, "name", "")
                                    fc_args = dict(getattr(fc, "args", None) or {})
                                    if fc_name == "propose_steps":
                                        raw_actions = list(fc_args.get("steps") or [])[:6]
                                    elif fc_name == "propose_action":
                                        raw_actions = [fc_args]
                                    else:
                                        responses.append(
                                            types.FunctionResponse(
                                                id=getattr(fc, "id", None),
                                                name=fc_name or "unknown",
                                                response={"ok": False, "error": "Unsupported tool"},
                                            )
                                        )
                                        continue

                                    batch_results: list[dict[str, Any]] = []
                                    last_payload: dict[str, Any] = {"ok": False, "error": "No steps provided"}
                                    for args in raw_actions:
                                        step += 1
                                        action = ProposedAction.model_validate(dict(args or {}))
                                        sig = action.signature()
                                        app_name = _extract_app_name(action)
                                        is_open_app = action.operation.casefold() == "open_app"

                                        if is_open_app and app_name and app_name in opened_apps:
                                            _live_log(f"[{step}/{self.max_iterations}] skip duplicate open_app({app_name})")
                                            self._emit_step(f"[{step}/{self.max_iterations}] {app_name} already open")
                                            response_payload: dict[str, Any] = {
                                                "ok": True,
                                                "already_done": True,
                                                "message": f"{app_name} is already open. Move to the next step or set done=true.",
                                            }
                                            next_status = "completed" if action.done else "running"
                                        elif failed_sigs.get(sig, 0) >= 2 and not action.done:
                                            _live_log(f"[{step}/{self.max_iterations}] block repeated failing target {action.target!r}")
                                            self._emit_step(f"[{step}/{self.max_iterations}] target missing — use tab/hotkey/ui_names")
                                            response_payload = {
                                                "ok": False,
                                                "repeated_failure": True,
                                                "message": (
                                                    f"{action.app}.{action.operation} target={action.target!r} already failed twice. "
                                                    "Switch to press_key('tab'), hotkey, or an exact ui_names entry."
                                                ),
                                            }
                                            next_status = "running"
                                        elif last_verified_sig is not None and sig == last_verified_sig and not action.done:
                                            _live_log(f"[{step}/{self.max_iterations}] skip repeated {action.app}.{action.operation}")
                                            response_payload = {
                                                "ok": True,
                                                "repeated_action": True,
                                                "message": f"{action.app}.{action.operation} just succeeded. Move to next step.",
                                            }
                                            next_status = "running"
                                        else:
                                            _live_log(f"[{step}/{self.max_iterations}] {action.app}.{action.operation} target={action.target!r}")
                                            self._emit_step(f"[{step}/{self.max_iterations}] {action.app}.{action.operation}...")
                                            response_payload, trace_event, next_status = (
                                                self._handle_proposed_action(
                                                    task_id=task_id,
                                                    step=step,
                                                    action=action,
                                                    rejections=rejections,
                                                    authorized_scope=scope,
                                                    cancel_epoch_at_plan=start_cancel_epoch,
                                                )
                                            )
                                            trace_events.append(trace_event)
                                            verified = bool(response_payload.get("verified"))
                                            outcome = (
                                                "verified"
                                                if verified
                                                else ("blocked" if response_payload.get("blocked") else "unverified")
                                            )
                                            recent_history.append({
                                                "step": step,
                                                "app": action.app,
                                                "operation": action.operation,
                                                "outcome": outcome,
                                                "details": str(response_payload.get("details") or response_payload.get("reason") or "")[:120],
                                            })
                                            if not response_payload.get("blocked"):
                                                if is_open_app and app_name:
                                                    opened_apps.add(app_name)
                                            if verified:
                                                last_verified_sig = sig
                                                failed_sigs.pop(sig, None)
                                            elif not response_payload.get("blocked"):
                                                failed_sigs[sig] = failed_sigs.get(sig, 0) + 1

                                        batch_results.append({
                                            "step": step,
                                            "app": action.app,
                                            "operation": action.operation,
                                            "ok": bool(response_payload.get("ok")),
                                            "details": response_payload.get("details") or response_payload.get("reason") or response_payload.get("message") or "",
                                        })
                                        last_payload = response_payload

                                        if next_status in {"completed", "rejected", "interrupted"}:
                                            status = next_status
                                            stop_event.set()
                                            break
                                        if step >= self.max_iterations:
                                            status = "max_iterations"
                                            stop_event.set()
                                            break
                                        if not response_payload.get("ok"):
                                            break

                                    final_resp = (
                                        {
                                            "ok": all(r["ok"] for r in batch_results),
                                            "executed_steps": batch_results,
                                            "opened_apps": sorted(opened_apps),
                                            "recent_history": recent_history[-5:],
                                        }
                                        if fc_name == "propose_steps"
                                        else {
                                            **last_payload,
                                            "completed_steps": len(recent_history),
                                            "opened_apps": sorted(opened_apps),
                                            "recent_history": recent_history[-5:],
                                        }
                                    )
                                    responses.append(
                                        types.FunctionResponse(
                                            id=getattr(fc, "id", None),
                                            name=fc_name,
                                            response=final_resp,
                                        )
                                    )
                                    if stop_event.is_set():
                                        break

                                if responses:
                                    force_next_frame = True
                                    await session.send_tool_response(function_responses=responses)
                                    # Force an immediate fresh frame + full UI/history context
                                    # after every action/batch instead of waiting for the next tick.
                                    if not stop_event.is_set():
                                        await send_one_frame()
                                        ui_ctx = ""
                                        try:
                                            ui_ctx = await asyncio.wait_for(
                                                asyncio.to_thread(
                                                    _summarize_ui_context, self.executor
                                                ),
                                                timeout=1.0,
                                            )
                                        except Exception:  # noqa: BLE001
                                            pass
                                        parts = [
                                            f"STATE | step={step}/{self.max_iterations}",
                                            f"opened={sorted(opened_apps)}",
                                        ]
                                        if recent_history:
                                            last_item = recent_history[-1]
                                            parts.append(
                                                f"last={last_item['app']}.{last_item['operation']} ({last_item['outcome']})"
                                            )
                                            if last_item.get("details"):
                                                parts.append(f"detail={last_item['details']!r}")
                                            if len(recent_history) > 1:
                                                done_list = [
                                                    f"{h['step']}:{h['operation']}={h['outcome']}"
                                                    for h in recent_history[-5:]
                                                ]
                                                parts.append(f"history={done_list}")
                                        if ui_ctx:
                                            parts.append(ui_ctx)
                                        state_delta = " | ".join(parts)
                                        _live_log(state_delta)
                                        await session.send_realtime_input(text=state_delta)

                                if stop_event.is_set() or session_needs_reconnect:
                                    break
                    finally:
                        streamer.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await streamer

                if session_needs_reconnect and not stop_event.is_set():
                    reconnects += 1
                    continue
                break
            except Exception as exc:  # noqa: BLE001
                if not stop_event.is_set() and reconnects < max_reconnects:
                    reconnects += 1
                    logger.warning(
                        "Live session dropped (%s); reconnecting (%d/%d) with short-term history.",
                        exc,
                        reconnects,
                        max_reconnects,
                    )
                    self._emit_step(f"Live session dropped — reconnecting ({reconnects}/{max_reconnects})...")
                    await asyncio.sleep(1.0)
                    continue
                logger.exception("LiveVideoAgentLoop failed")
                status = "failed"
                error = str(exc)
                break

        stop_event.set()
        return {
            "task_id": task_id,
            "status": status,
            "error": error,
            "iterations": step,
            "frames_sent": frames_sent,
            "frames_skipped": frames_skipped,
            "trace_events": trace_events,
            "transcripts": transcripts,
        }
