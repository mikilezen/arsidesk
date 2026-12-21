"""Unit tests for the Skydive-beta modules on exp/skydive-beta."""

from __future__ import annotations

import asyncio
import sys
import types as pytypes
from typing import Any

from arsidesk.agent.live_loop import LiveVideoAgentLoop
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.policy.kill_switch import ControlPlane
from arsidesk.verify.pre_injection import (
    LivelockGuard,
    OverlayRegion,
    PreconditionToken,
    Rect,
    verify_pre_injection,
)
from cua.delta import PixelBBox, TiledDeltaEncoder, hash_bbox_region


def _solid_rgb(w: int, h: int, color: tuple[int, int, int] = (20, 30, 40)) -> bytearray:
    return bytearray(list(color) * (w * h))


def _paint_rect(
    buf: bytearray, w: int, x: int, y: int, rw: int, rh: int, color: tuple[int, int, int]
) -> None:
    row = bytes(color) * rw
    stride = w * 3
    for yy in range(y, y + rh):
        base = yy * stride + x * 3
        buf[base : base + rw * 3] = row


def test_tiled_delta_skips_identical_and_ignored_clock_tile() -> None:
    w, h = 64, 64
    enc = TiledDeltaEncoder(
        grid_x=8,
        grid_y=8,
        tile_diff_threshold=0.02,
        global_diff_threshold=0.05,
        keyframe_interval_frames=10,
        keyframe_max_ms=2000.0,
    )
    frame = _solid_rgb(w, h)
    r1 = enc.encode(frame, width=w, height=h, timestamp_ms=0.0)
    assert r1.sent is True
    assert r1.is_keyframe is True

    # Identical frame is skipped.
    r2 = enc.encode(frame, width=w, height=h, timestamp_ms=33.0)
    assert r2.sent is False

    # Mutate ONLY top-right ignore-mask tile (7, 0) -> still skipped.
    _paint_rect(frame, w, 56, 0, 8, 8, (255, 255, 255))
    r3 = enc.encode(frame, width=w, height=h, timestamp_ms=66.0)
    assert r3.sent is False

    # Mutate an unmasked tile -> sends compact delta.
    _paint_rect(frame, w, 8, 8, 8, 8, (220, 60, 60))
    r4 = enc.encode(frame, width=w, height=h, timestamp_ms=99.0)
    assert r4.sent is True
    assert r4.is_keyframe is False
    assert r4.changed_tile_count == 1

    # Heartbeat triggers keyframe after keyframe_max_ms.
    r5 = enc.encode(frame, width=w, height=h, timestamp_ms=2500.0)
    assert r5.sent is True
    assert r5.is_keyframe is True


def test_hash_bbox_region_changes_on_pixel_diff() -> None:
    w, h = 32, 32
    buf = _solid_rgb(w, h)
    bbox = PixelBBox(4, 4, 8, 8)
    h1 = hash_bbox_region(buf, width=w, height=h, channels=3, bbox=bbox)
    _paint_rect(buf, w, 4, 4, 8, 8, (100, 120, 140))
    h2 = hash_bbox_region(buf, width=w, height=h, channels=3, bbox=bbox)
    assert h1 != h2


def test_control_plane_mouse_esc_and_audio_barge_in() -> None:
    cp = ControlPlane(mouse_deadzone_px=4, double_esc_window_ms=1000.0)
    assert cp.snapshot_epoch() == 0

    # Synthetic or sub-deadzone mouse moves never cancel.
    assert cp.trigger_mouse_override(20, synthetic=True, timestamp_ms=10.0) is False
    assert cp.trigger_mouse_override(4, synthetic=False, timestamp_ms=20.0) is False
    assert cp.snapshot_epoch() == 0

    # Physical move > deadzone cancels.
    assert cp.trigger_mouse_override(5, synthetic=False, timestamp_ms=30.0) is True
    assert cp.is_cancelled_since(0) is True
    assert cp.last_event is not None and cp.last_event.kind == "mouse_override"

    # Double-Esc outside window does not cancel; inside window cancels.
    e1 = cp.snapshot_epoch()
    assert cp.trigger_esc_key(timestamp_ms=100.0) is False
    assert cp.trigger_esc_key(timestamp_ms=1500.0) is False
    assert cp.snapshot_epoch() == e1
    assert cp.trigger_esc_key(timestamp_ms=2100.0) is True
    assert cp.last_event.kind == "double_esc"

    # Audio barge-in cancels immediately.
    e2 = cp.snapshot_epoch()
    assert cp.trigger_audio_barge_in(timestamp_ms=2200.0) is True
    assert cp.is_cancelled_since(e2) is True
    assert cp.last_event.kind == "audio_barge_in"


def test_pre_injection_verifier_modal_toast_stale_and_livelock() -> None:
    target = Rect(10, 40, 50, 20)
    tok = PreconditionToken(
        plan_frame_seq=1,
        target_id="btn_save",
        target_bbox=target,
        target_bbox_hash=b"abc12345",
        ui_epoch=1,
        modal_epoch=0,
        cancel_epoch=0,
    )

    # Non-overlapping transient toast is ignored.
    toast = OverlayRegion("toast", Rect(200, 0, 80, 20), blocking=False)
    ok_res = verify_pre_injection(
        tok,
        live_cancel_epoch=0,
        live_target_bbox=target,
        live_target_hash=b"abc12345",
        active_overlays=[toast],
    )
    assert ok_res.ok is True
    assert ok_res.status == "OK"

    # Cancel epoch pre-empts immediately.
    cancel_res = verify_pre_injection(
        tok,
        live_cancel_epoch=1,
        live_target_bbox=target,
        live_target_hash=b"abc12345",
    )
    assert cancel_res.status == "ABORTED_INTERRUPTED"

    # Blocking modal triggers modal race and livelock guard escalates on retry 4.
    guard = LivelockGuard(max_retries=3, base_backoff_ms=50.0, max_backoff_ms=200.0)
    modal = OverlayRegion("update_modal", Rect(0, 0, 100, 100), blocking=True)
    backoffs: list[float] = []
    for _ in range(3):
        r = verify_pre_injection(
            tok,
            live_cancel_epoch=0,
            live_target_bbox=target,
            live_target_hash=b"abc12345",
            active_overlays=[modal],
            livelock_guard=guard,
        )
        assert r.status == "ABORTED_MODAL_RACE"
        backoffs.append(r.backoff_ms)
    assert backoffs == [50.0, 100.0, 200.0]

    esc_res = verify_pre_injection(
        tok,
        live_cancel_epoch=0,
        live_target_bbox=target,
        live_target_hash=b"abc12345",
        active_overlays=[modal],
        livelock_guard=guard,
    )
    assert esc_res.status == "ABORTED_LIVELOCK_GUARD"


def test_live_loop_aborts_before_execute_when_control_plane_cancelled(monkeypatch: Any) -> None:
    fake_types = pytypes.SimpleNamespace(
        Blob=lambda data, mime_type: pytypes.SimpleNamespace(data=data, mime_type=mime_type),
        FunctionResponse=lambda id, name, response: pytypes.SimpleNamespace(
            id=id, name=name, response=response
        ),
        LiveConnectConfig=lambda **kwargs: pytypes.SimpleNamespace(kwargs=kwargs),
        Content=lambda parts: pytypes.SimpleNamespace(parts=parts),
        Part=lambda text: pytypes.SimpleNamespace(text=text),
        AudioTranscriptionConfig=lambda: object(),
        Modality=pytypes.SimpleNamespace(AUDIO="AUDIO", TEXT="TEXT"),
    )
    fake_genai = pytypes.SimpleNamespace(types=fake_types)
    monkeypatch.setitem(sys.modules, "google", pytypes.SimpleNamespace(genai=fake_genai))
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    cp = ControlPlane()

    class _Session:
        def __init__(self) -> None:
            self.sent = False
            self.tool_responses: list[Any] = []

        async def __aenter__(self) -> _Session:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def send_realtime_input(self, **_kwargs: Any) -> None:
            return None

        async def send_tool_response(self, *, function_responses: list[Any]) -> None:
            self.tool_responses.append(function_responses)

        async def receive(self):
            if not self.sent:
                self.sent = True
                # Trigger out-of-band double-Esc before tool execution!
                cp.trigger_esc_key(timestamp_ms=10.0)
                cp.trigger_esc_key(timestamp_ms=250.0)
                fc = pytypes.SimpleNamespace(
                    id="c-1",
                    name="propose_action",
                    args={
                        "app": "generic",
                        "operation": "open_app",
                        "parameters": {"app": "notepad"},
                        "reason": "Open Notepad",
                        "done": True,
                    },
                )
                yield pytypes.SimpleNamespace(
                    go_away=None,
                    server_content=None,
                    tool_call=pytypes.SimpleNamespace(function_calls=[fc]),
                )
            await asyncio.sleep(0.02)

    class _Executor:
        def __init__(self) -> None:
            self.calls = 0

        def execute(self, _action: Any, _decision: Any) -> dict[str, Any]:
            self.calls += 1
            return {"isError": False, "structuredContent": {"ok": True}}

    session = _Session()
    executor = _Executor()
    client = pytypes.SimpleNamespace(
        aio=pytypes.SimpleNamespace(live=pytypes.SimpleNamespace(connect=lambda **_kw: session))
    )

    loop = LiveVideoAgentLoop(
        executor=executor,  # type: ignore[arg-type]
        policy_engine=PolicyEngine(PolicyConfig()),
        control_plane=cp,
        frame_capture=lambda: b"\xff\xd8jpeg\xff\xd9",
        frame_interval_s=0.1,
        client=client,
    )
    result = asyncio.run(loop.run(task_id="t-int", instruction="Open Notepad"))
    assert executor.calls == 0
    assert result["status"] == "interrupted"
    assert session.tool_responses[0][0].response["interrupted"] is True


def test_interrupt_detector_deadzone_synthetic_and_double_esc() -> None:
    from cua.interrupt_hook import InterruptDetector

    mouse_events: list[int] = []
    esc_events: list[int] = []
    det = InterruptDetector(
        mouse_deadzone_px=4,
        double_esc_window_ms=1000.0,
        on_mouse_override=mouse_events.append,
        on_double_esc=lambda: esc_events.append(1),
    )

    assert det.process_cursor_sample(100, 100, now_ms=0.0) is False
    assert det.process_cursor_sample(104, 100, now_ms=20.0) is False
    assert det.process_cursor_sample(110, 100, now_ms=40.0) is True
    assert mouse_events == [6]

    # Synthetic window suppresses self-interruption.
    det.mark_synthetic(200.0, now_ms=100.0)
    assert det.process_cursor_sample(400, 400, now_ms=150.0) is False
    assert mouse_events == [6]

    # Held Esc key does not double-fire; two rising edges within window do.
    assert det.process_esc_sample(True, now_ms=300.0) is False
    assert det.process_esc_sample(True, now_ms=350.0) is False
    assert det.process_esc_sample(False, now_ms=400.0) is False
    assert det.process_esc_sample(True, now_ms=900.0) is True
    assert esc_events == [1]


def test_live_loop_pre_injection_modal_abort_skips_execute(monkeypatch: Any) -> None:
    fake_types = pytypes.SimpleNamespace(
        Blob=lambda data, mime_type: pytypes.SimpleNamespace(data=data, mime_type=mime_type),
        FunctionResponse=lambda id, name, response: pytypes.SimpleNamespace(
            id=id, name=name, response=response
        ),
        LiveConnectConfig=lambda **kwargs: pytypes.SimpleNamespace(kwargs=kwargs),
        Content=lambda parts: pytypes.SimpleNamespace(parts=parts),
        Part=lambda text: pytypes.SimpleNamespace(text=text),
        AudioTranscriptionConfig=lambda: object(),
        Modality=pytypes.SimpleNamespace(AUDIO="AUDIO", TEXT="TEXT"),
    )
    fake_genai = pytypes.SimpleNamespace(types=fake_types)
    monkeypatch.setitem(sys.modules, "google", pytypes.SimpleNamespace(genai=fake_genai))
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    class _Session:
        def __init__(self) -> None:
            self.sent = False
            self.tool_responses: list[Any] = []

        async def __aenter__(self) -> _Session:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def send_realtime_input(self, **_kwargs: Any) -> None:
            return None

        async def send_tool_response(self, *, function_responses: list[Any]) -> None:
            self.tool_responses.append(function_responses)

        async def receive(self):
            if not self.sent:
                self.sent = True
                fc = pytypes.SimpleNamespace(
                    id="c-modal",
                    name="propose_action",
                    args={
                        "app": "generic",
                        "operation": "open_app",
                        "parameters": {"app": "notepad"},
                        "reason": "Open Notepad",
                        "done": True,
                    },
                )
                yield pytypes.SimpleNamespace(
                    go_away=None,
                    server_content=None,
                    tool_call=pytypes.SimpleNamespace(function_calls=[fc]),
                )
            await asyncio.sleep(0.02)

    class _Executor:
        def __init__(self) -> None:
            self.calls = 0

        def execute(self, _action: Any, _decision: Any) -> dict[str, Any]:
            self.calls += 1
            return {"isError": False, "structuredContent": {"ok": True}}

    session = _Session()
    executor = _Executor()
    client = pytypes.SimpleNamespace(
        aio=pytypes.SimpleNamespace(live=pytypes.SimpleNamespace(connect=lambda **_kw: session))
    )

    def _modal_snapshot(_action: Any):
        tok = PreconditionToken(
            plan_frame_seq=1,
            target_id="btn_ok",
            target_bbox=Rect(10, 10, 40, 20),
            target_bbox_hash=b"hash1234",
            ui_epoch=1,
            modal_epoch=0,
            cancel_epoch=0,
        )
        return tok, Rect(10, 10, 40, 20), b"hash1234", [OverlayRegion("popup", Rect(0, 0, 80, 80), blocking=True)]

    loop = LiveVideoAgentLoop(
        executor=executor,  # type: ignore[arg-type]
        policy_engine=PolicyEngine(PolicyConfig()),
        frame_capture=lambda: b"\xff\xd8jpeg\xff\xd9",
        frame_interval_s=0.1,
        client=client,
        pre_injection_snapshot=_modal_snapshot,
        delta_gate=lambda _frame: False,
        max_iterations=1,
    )
    result = asyncio.run(loop.run(task_id="t-modal", instruction="Open Notepad"))
    assert executor.calls == 0
    assert result["status"] == "max_iterations"
    resp = session.tool_responses[0][0].response
    assert resp["aborted"] is True
    assert resp["status"] == "ABORTED_MODAL_RACE"
    assert resp["backoff_ms"] == 50.0


def test_server_interrupt_endpoint() -> None:
    from fastapi.testclient import TestClient

    from arsidesk.server import create_app

    app = create_app(auth_token="test-token")
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-token"}

    r0 = client.get("/interrupt", headers=headers)
    assert r0.status_code == 200
    assert r0.json()["cancel_epoch"] == 0

    r1 = client.post(
        "/interrupt",
        headers=headers,
        json={"kind": "mouse_override", "delta_px": 2, "synthetic": False},
    )
    assert r1.status_code == 200
    assert r1.json()["cancelled"] is False

    r2 = client.post(
        "/interrupt",
        headers=headers,
        json={"kind": "audio_barge_in"},
    )
    assert r2.status_code == 200
    assert r2.json()["cancelled"] is True
    assert r2.json()["cancel_epoch"] == 1
    assert r2.json()["last_event"]["kind"] == "audio_barge_in"

    r3 = client.post(
        "/interrupt",
        headers=headers,
        json={"kind": "stop_button"},
    )
    assert r3.status_code == 200
    assert r3.json()["cancel_epoch"] == 2

    r_bad = client.post(
        "/interrupt",
        headers=headers,
        json={"kind": "invalid_kind"},
    )
    assert r_bad.status_code == 400

