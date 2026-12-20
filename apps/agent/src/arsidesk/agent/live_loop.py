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
from arsidesk.policy.rejection import RejectionStore
from arsidesk.trace.recorder import build_trace_event
from arsidesk.verify.checker import verify_execution

ApprovalCallback = Callable[[ProposedAction, PolicyDecision], bool]
StepCallback = Callable[[str, dict[str, Any]], None]
FrameCapture = Callable[[], bytes]

logger = logging.getLogger(__name__)

DEFAULT_LIVE_MODEL = "gemini-4-live"

PROPOSE_ACTION_DECLARATION: dict[str, Any] = {
    "name": "propose_action",
    "description": (
        "Propose a single GUI/computer action for ArsiDesk to classify, check "
        "against policy, optionally request user approval, execute, and verify. "
        "Set done=true when the user's task is complete."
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


def capture_screen_jpeg(quality: int = 70) -> bytes:
    """Capture the current primary screen and encode it as JPEG bytes."""
    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError(
            "pyautogui (with Pillow) is required for default screen capture "
            "in LiveVideoAgentLoop; pass a custom frame_capture callable instead."
        ) from exc

    screenshot = pyautogui.screenshot()
    buffer = io.BytesIO()
    screenshot.convert("RGB").save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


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
        frame_interval_s: float = 1.0,
        model: str | None = None,
        max_iterations: int = 25,
        client: Any | None = None,
        system_instruction: str = "",
        response_modalities: list[str] | None = None,
    ) -> None:
        self.executor = executor
        self.policy_engine = policy_engine or PolicyEngine()
        self.approval_callback = approval_callback
        self.on_step = on_step
        self.pause_check = pause_check
        self.frame_capture = frame_capture or capture_screen_jpeg
        self.frame_interval_s = max(0.1, frame_interval_s)
        self.model = model or os.getenv("ARSIDESK_GEMINI_LIVE_MODEL", DEFAULT_LIVE_MODEL)
        self.max_iterations = max(1, max_iterations)
        self._client = client
        self.system_instruction = system_instruction or (
            "You are ArsiDesk's live desktop agent. Observe the continuous video "
            "stream of the Windows desktop and call `propose_action` for each "
            "single action needed to accomplish the user's instruction. Wait for "
            "each tool response before proposing the next action. Never retry a "
            "rejected action via another route. Set done=true when finished."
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
            "tools": [{"function_declarations": [PROPOSE_ACTION_DECLARATION]}],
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
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        """Run classify -> policy -> (approval) -> execute -> verify -> trace."""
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
        """Run a live video streaming session until done, rejected/stopped, or max_iterations."""
        from google.genai import types

        scope = list(authorized_scope or [])
        rejections = RejectionStore()
        trace_events: list[dict[str, Any]] = []
        transcripts: list[str] = []
        status = "running"
        error: str | None = None
        step = 0
        stop_event = asyncio.Event()
        config = self._build_connect_config()

        self._emit_step("Connecting live video stream...")
        async with self.client.aio.live.connect(model=self.model, config=config) as session:

            async def stream_frames() -> None:
                while not stop_event.is_set():
                    try:
                        frame = await asyncio.to_thread(self.frame_capture)
                        await session.send_realtime_input(
                            video=types.Blob(data=frame, mime_type="image/jpeg")
                        )
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Live frame capture/send failed: %s", exc)
                    try:
                        await asyncio.wait_for(
                            stop_event.wait(), timeout=self.frame_interval_s
                        )
                    except TimeoutError:
                        continue

            streamer = asyncio.create_task(stream_frames())
            try:
                await session.send_realtime_input(text=instruction)

                while not stop_event.is_set():
                    async for msg in session.receive():
                        if getattr(msg, "go_away", None) is not None:
                            logger.info("Live API GoAway received; ending session cleanly.")
                            status = "stopped"
                            stop_event.set()
                            break

                        sc = getattr(msg, "server_content", None)
                        if sc and getattr(sc, "output_transcription", None):
                            text = getattr(sc.output_transcription, "text", None)
                            if text:
                                transcripts.append(text)

                        tool_call = getattr(msg, "tool_call", None)
                        function_calls = getattr(tool_call, "function_calls", None) or []
                        if not function_calls:
                            continue

                        responses: list[Any] = []
                        for fc in function_calls:
                            if getattr(fc, "name", "") != "propose_action":
                                responses.append(
                                    types.FunctionResponse(
                                        id=getattr(fc, "id", None),
                                        name=getattr(fc, "name", "unknown"),
                                        response={"ok": False, "error": "Unsupported tool"},
                                    )
                                )
                                continue

                            step += 1
                            args = dict(getattr(fc, "args", None) or {})
                            action = ProposedAction.model_validate(args)
                            response_payload, trace_event, next_status = (
                                self._handle_proposed_action(
                                    task_id=task_id,
                                    step=step,
                                    action=action,
                                    rejections=rejections,
                                    authorized_scope=scope,
                                )
                            )
                            trace_events.append(trace_event)
                            responses.append(
                                types.FunctionResponse(
                                    id=getattr(fc, "id", None),
                                    name="propose_action",
                                    response=response_payload,
                                )
                            )

                            if action.done or next_status in {"completed", "rejected"}:
                                status = next_status
                                stop_event.set()
                                break
                            if step >= self.max_iterations:
                                status = "max_iterations"
                                stop_event.set()
                                break

                        if responses:
                            await session.send_tool_response(function_responses=responses)

                        if stop_event.is_set():
                            break
            except Exception as exc:  # noqa: BLE001
                logger.exception("LiveVideoAgentLoop failed")
                status = "failed"
                error = str(exc)
            finally:
                stop_event.set()
                streamer.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await streamer

        return {
            "task_id": task_id,
            "status": status,
            "error": error,
            "iterations": step,
            "trace_events": trace_events,
            "transcripts": transcripts,
        }
