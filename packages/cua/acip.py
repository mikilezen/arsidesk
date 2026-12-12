"""ACIP 0.1: a transport-neutral tool contract for computer interaction.

ACIP means ArsiDesk Computer Interaction Protocol. This module describes and routes
MCP-shaped tools; it does not implement MCP's JSON-RPC transports.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from .apps import list_apps
from .errors import TaskValidationError
from .registry import COMMON_KEYS, list_actions, validate_task

PROTOCOL = "arsidesk-computer-interaction"
VERSION = "0.1.0"

APP_PROFILE_SCHEMA = {
    "oneOf": [
        {"type": "string", "description": "Name of a registered app profile."},
        {
            "type": "object",
            "description": "Inline profile for an app not yet registered by name.",
            "properties": {
                "name": {"type": "string"},
                "display_name": {"type": "string"},
                "base": {"type": "string", "description": "Optional registered profile to extend."},
                "window_spec": {
                    "type": "object",
                    "properties": {
                        "class_names": {"type": "array", "items": {"type": "string"}},
                        "title_regex": {"type": "string"},
                        "titles": {"type": "array", "items": {"type": "string"}},
                        "process_names": {"type": "array", "items": {"type": "string"}},
                    },
                    "additionalProperties": True,
                },
                "search_term": {"type": "string"},
                "result_names": {"type": "array", "items": {"type": "string"}},
                "launch_command": {"type": "array", "items": {"type": "string"}},
                "launch_uri": {"type": "string"},
                "auto_launch": {"type": "boolean"},
            },
            "anyOf": [{"required": ["name"]}, {"required": ["display_name"]}, {"required": ["base"]}],
            "additionalProperties": True,
        },
    ]
}

ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "description": "Registered visible-UI action name."},
        "label": {"type": "string", "description": "Human-readable description recorded in the trajectory."},
    },
    "required": ["type"],
    "additionalProperties": True,
}

TASK_SCHEMA = {
    "type": "object",
    "properties": {
        "task_id": {"type": "string", "description": "Stable ID for the task."},
        "goal": {"type": "string", "description": "Human-readable intended outcome."},
        "app": APP_PROFILE_SCHEMA,
        "values": {"type": "object"},
        "actions": {"type": "array", "items": ACTION_SCHEMA},
    },
    "required": ["task_id", "goal", "app", "values", "actions"],
    "additionalProperties": True,
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "computer.describe",
        "description": "List registered desktop apps and visible-UI actions the runner can perform.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "computer.observe",
        "description": "Return a UI Automation observation and an observation ID for an app window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app": APP_PROFILE_SCHEMA,
                "light": {"type": "boolean"},
                "include_screenshot": {
                    "type": "boolean",
                    "description": "Include a bounded JPEG screenshot as base64 in the JSON observation.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "computer.perform",
        "description": "Execute a task or continue it in bounded action chunks, returning JSON progress and observations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": TASK_SCHEMA,
                "session_id": {"type": "string", "description": "Resume the active task session."},
                "append_actions": {"type": "array", "items": ACTION_SCHEMA},
                "max_actions": {"type": "integer", "minimum": 0},
                "keep_open": {"type": "boolean", "description": "Keep the session open after its queued actions finish."},
                "finish": {"type": "boolean", "description": "Finish the active task after this chunk."},
                "cancel": {"type": "boolean", "description": "Mark the active task aborted and release the desktop session."},
                "expected_observation_id": {"type": "string"},
                "include_screenshot": {"type": "boolean"},
            },
            "oneOf": [{"required": ["task"]}, {"required": ["session_id"]}],
            "additionalProperties": False,
        },
    },
]


def _observation_id(observation: Any) -> str:
    if isinstance(observation, dict):
        stable = dict(observation)
        ui = stable.get("ui")
        if isinstance(ui, dict):
            ui_copy = dict(ui)
            ui_copy.pop("open_windows", None)
            stable["ui"] = ui_copy
        observation = stable
    canonical = json.dumps(observation, ensure_ascii=True, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _snapshot(
    runner: Any,
    light: Any = None,
    *,
    include_screenshot: bool = False,
) -> tuple[dict[str, Any], str]:
    ui = runner.observe_ui(light=light)
    document = None
    if hasattr(runner, "observe_document"):
        try:
            doc_obs = runner.observe_document()
            if isinstance(doc_obs, dict) and "error" not in doc_obs:
                document = doc_obs
        except Exception:  # noqa: BLE001
            document = None
    snapshot: dict[str, Any] = {"ui": ui}
    if document is not None:
        snapshot["document"] = document
    observation_id = _observation_id(snapshot)
    if include_screenshot:
        visual = None
        image = None
        try:
            image = runner.input.screenshot()
            visual_image = image.convert("L").resize((64, 36))
            visual = hashlib.sha256(visual_image.tobytes()).hexdigest()[:16]
        except Exception:  # noqa: BLE001, S110
            pass
        snapshot["visual_fingerprint"] = visual
        if image is None:
            snapshot["screenshot_error"] = "screenshot_unavailable"
        else:
            try:
                bounded = image.convert("RGB")
                bounded.thumbnail((1600, 900))
                buffer = BytesIO()
                bounded.save(buffer, format="JPEG", quality=78, optimize=True)
                snapshot["screenshot"] = {
                    "encoding": "base64",
                    "mime_type": "image/jpeg",
                    "width": bounded.width,
                    "height": bounded.height,
                    "data": base64.b64encode(buffer.getvalue()).decode("ascii"),
                }
            except Exception:  # noqa: BLE001
                snapshot["screenshot_error"] = "screenshot_encoding_failed"
    return snapshot, observation_id


def _tool_result(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=True, default=str)}],
        "structuredContent": payload,
        "isError": is_error,
    }


class ACIPToolBridge:
    """Expose describe/observe/perform tools to an MCP host or local experiment."""

    def __init__(self, runner: Any):
        self.runner = runner

    @staticmethod
    def tools() -> list[dict[str, Any]]:
        return json.loads(json.dumps(TOOL_DEFINITIONS))

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        arguments = arguments or {}
        try:
            if name == "computer.describe":
                return _tool_result({
                    "protocol": PROTOCOL,
                    "version": VERSION,
                    "apps": list_apps(),
                    "actions": [
                        {
                            "name": action.name,
                            "description": action.description,
                            "required": list(action.required),
                            "optional": list(action.optional),
                            "nested": list(action.nested),
                            "aliases": list(action.aliases),
                            "app": action.app or "any",
                        }
                        for action in list_actions()
                    ],
                    "tools": [tool["name"] for tool in self.tools()],
                    "common_action_fields": sorted(COMMON_KEYS),
                })

            if name == "computer.observe":
                app = arguments.get("app")
                if app:
                    adapter = self.runner.use_app(app)
                    adapter.window = adapter.find_window(self.runner)
                    if adapter.window is None and adapter.name != "generic":
                        from . import winapi

                        return _tool_result({
                            "protocol": PROTOCOL,
                            "error": "app_window_not_found",
                            "app": adapter.name,
                            "hint": "Open the app first or call computer.perform with an open_app action.",
                            "screen_size": winapi.screen_size(),
                            "open_windows": winapi.open_windows_summary(),
                        }, is_error=True)
                    if adapter.window is not None:
                        adapter.focus(self.runner, record=False)
                observation, observation_id = _snapshot(
                    self.runner,
                    light=arguments.get("light"),
                    include_screenshot=bool(arguments.get("include_screenshot", False)),
                )
                ui_state = observation.get("ui", {}) if isinstance(observation, dict) else {}
                self._last_window_name = (ui_state.get("window") or {}).get("name")
                return _tool_result({
                    "protocol": PROTOCOL,
                    "version": VERSION,
                    "app": self.runner.adapter.name if self.runner.adapter else None,
                    "observed_at": datetime.now(UTC).isoformat(),
                    "stage": {"status": "observed"},
                    "next_step": {"type": "computer.perform", "label": "Choose the next visible action from the current state."},
                    "observation_id": observation_id,
                    "current_state": observation,
                    "context": {
                        "window": ui_state.get("window"),
                        "foreground": ui_state.get("foreground"),
                        "focused": ui_state.get("focused"),
                    },
                    "accessible_data": ui_state.get("elements", []),
                    "observation": observation,
                })

            if name == "computer.perform":
                task = arguments.get("task")
                if not isinstance(task, dict):
                    raise TaskValidationError("computer.perform requires a task object.")
                for warning in validate_task(task):
                    self.runner.log.warning(warning)
                expected = arguments.get("expected_observation_id")
                first_type = (
                    str((task.get("actions") or [{}])[0].get("type", "")).casefold()
                    if isinstance(task.get("actions"), list) and task.get("actions")
                    else ""
                )
                if expected and first_type not in {"open_app", "launch_process", "wait", "checkpoint"}:
                    app = task.get("app") or self.runner.default_app
                    adapter = self.runner.use_app(app)
                    adapter.window = adapter.find_window(self.runner)
                    if adapter.window is None:
                        return _tool_result({
                            "protocol": PROTOCOL,
                            "error": "app_window_not_found",
                            "app": adapter.name,
                            "hint": "Observe the same app before using expected_observation_id.",
                        }, is_error=True)
                    adapter.focus(self.runner, record=False)
                    current_obs, current_id = _snapshot(self.runner, light=True)
                    if current_id != expected:
                        # Only treat as stale if the window title/class changed; ignore minor UIA element jitter.
                        cur_win = ((current_obs.get("ui") or {}).get("window") or {}).get("name")
                        prev_win = getattr(self, "_last_window_name", cur_win)
                        if cur_win != prev_win:
                            return _tool_result({
                                "protocol": PROTOCOL,
                                "error": "stale_observation",
                                "expected_observation_id": expected,
                                "current_observation_id": current_id,
                                "hint": "Observe again and resolve a fresh target before acting.",
                            }, is_error=True)
                run_dir = self.runner.run(task)
                summary_path = Path(run_dir) / "summary.json"
                summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
                final_observation, observation_id = _snapshot(
                    self.runner,
                    include_screenshot=bool(arguments.get("include_screenshot", False)),
                )
                ui_state = final_observation.get("ui", {}) if isinstance(final_observation, dict) else {}
                completed = len(task.get("actions", []))
                last_action = task.get("actions", [])[-1] if completed else None
                last_completed_step = None
                if isinstance(last_action, dict):
                    last_completed_step = {
                        "number": completed,
                        "type": last_action.get("type"),
                        "label": last_action.get("label", last_action.get("type", "Completed action")),
                    }
                return _tool_result({
                    "protocol": PROTOCOL,
                    "version": VERSION,
                    "ok": summary.get("status") == "complete",
                    "status": summary.get("status", "complete"),
                    "complete": summary.get("status") == "complete",
                    "task_id": task.get("task_id"),
                    "run_directory": str(run_dir),
                    "summary": summary,
                    "stage": {"status": summary.get("status", "complete"), "completed_actions": completed,
                              "total_actions": completed, "last_completed_step": last_completed_step},
                    "next_step": None,
                    "observation_id": observation_id,
                    "current_state": final_observation,
                    "accessible_data": ui_state.get("elements", []),
                    "observation": final_observation,
                })

            raise TaskValidationError(f"Unknown ACIP tool {name!r}.")
        except Exception as exc:  # noqa: BLE001
            error = {
                "protocol": PROTOCOL,
                "error": type(exc).__name__,
                "message": str(exc),
                "hint": getattr(exc, "hint", ""),
            }
            run_dir = self.runner.recorder.run_dir
            if run_dir is not None:
                error["run_directory"] = str(run_dir)
            try:
                current_state, observation_id = _snapshot(
                    self.runner,
                    include_screenshot=bool(arguments.get("include_screenshot", False)),
                )
                ui_state = current_state.get("ui", {}) if isinstance(current_state, dict) else {}
                error.update(
                    observation_id=observation_id,
                    current_state=current_state,
                    accessible_data=ui_state.get("elements", []),
                    stage={"status": "failed"},
                    next_step={
                        "type": "computer.observe",
                        "label": "Review the current state and failed step before retrying.",
                    },
                )
            except Exception as observe_exc:  # noqa: BLE001
                error["state_error"] = f"{type(observe_exc).__name__}: {observe_exc}"
            return _tool_result(error, is_error=True)
