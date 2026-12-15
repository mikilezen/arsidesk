"""Plain JSON request/response adapter for integrating office_cua with host software."""

from __future__ import annotations

import copy
import json
import traceback
import uuid
from pathlib import Path
from typing import Any

from .acip import APP_PROFILE_SCHEMA, PROTOCOL, TASK_SCHEMA, VERSION, ACIPToolBridge
from .registry import COMMON_KEYS, validate_task

METHODS = ("computer.describe", "computer.observe", "computer.perform")

REQUEST_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "office_cua plugin request",
    "type": "object",
    "properties": {
        "protocol": {"const": PROTOCOL},
        "version": {"const": VERSION},
        "id": {"type": ["string", "integer"]},
        "method": {"enum": list(METHODS)},
        "params": {"type": "object"},
    },
    "required": ["protocol", "version", "id", "method", "params"],
    "additionalProperties": False,
}

RESPONSE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "office_cua plugin response",
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "protocol": {"const": PROTOCOL},
                "version": {"const": VERSION},
                "id": {"type": ["string", "integer", "null"]},
                "ok": {"const": True},
                "result": {},
            },
            "required": ["protocol", "version", "id", "ok", "result"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "protocol": {"const": PROTOCOL},
                "version": {"const": VERSION},
                "id": {"type": ["string", "integer", "null"]},
                "ok": {"const": False},
                "error": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string"},
                        "message": {"type": "string"},
                        "hint": {"type": "string"},
                        "details": {},
                    },
                    "required": ["code", "message"],
                    "additionalProperties": False,
                },
            },
            "required": ["protocol", "version", "id", "ok", "error"],
            "additionalProperties": False,
        },
    ],
}


def make_request(method: str, params: dict[str, Any], *, request_id: str | int) -> dict[str, Any]:
    """Build the canonical request envelope used by tasks and host software."""
    return {
        "protocol": PROTOCOL,
        "version": VERSION,
        "id": request_id,
        "method": method,
        "params": params,
    }


def _json_value(value: Any) -> Any:
    """Normalize bridge results to values that every JSON host can consume."""
    return json.loads(json.dumps(value, ensure_ascii=True, default=str))


def _step_state(task: dict[str, Any], completed: int, status: str) -> dict[str, Any]:
    actions = task.get("actions", [])
    total = len(actions)
    completed = max(0, min(int(completed), total))
    next_action = actions[completed] if status == "in_progress" and completed < total else None
    next_step = None
    if isinstance(next_action, dict):
        next_step = {
            "number": completed + 1,
            "type": next_action.get("type"),
            "label": next_action.get("label", next_action.get("type", "Continue task")),
        }
    last_action = actions[completed - 1] if completed else None
    last_completed_step = None
    if isinstance(last_action, dict):
        last_completed_step = {
            "number": completed,
            "type": last_action.get("type"),
            "label": last_action.get("label", last_action.get("type", "Completed action")),
        }
    return {
        "stage": {
            "status": status,
            "completed_actions": completed,
            "total_actions": total,
            "last_completed_step": last_completed_step,
        },
        "next_step": next_step,
    }


def _state_fields(observation_result: dict[str, Any]) -> dict[str, Any]:
    payload = observation_result.get("structuredContent", {})
    observation = payload.get("observation") if isinstance(payload, dict) else None
    if not isinstance(observation, dict):
        return {"observation_error": payload}
    ui = observation.get("ui") if isinstance(observation.get("ui"), dict) else {}
    return {
        "observation_id": payload.get("observation_id"),
        "current_state": observation,
        "context": {
            "window": ui.get("window"),
            "foreground": ui.get("foreground"),
            "focused": ui.get("focused"),
        },
        "accessible_data": ui.get("elements", []),
    }


class ComputerUsePlugin:
    """Wrap ACIP tools in one consistent JSON-in/JSON-out interface.

    The class is transport-neutral. A host can call ``handle`` directly or use
    ``office_cua.plugin_stdio`` to exchange one JSON request/response per line.
    """

    request_schema = REQUEST_SCHEMA
    response_schema = RESPONSE_SCHEMA

    def __init__(self, bridge: ACIPToolBridge):
        self.bridge = bridge
        # The desktop is a single shared input surface, so this runner supports one
        # active task session at a time. Sessions persist for the life of this plugin.
        self._session: dict[str, Any] | None = None

    @staticmethod
    def _response(request_id: Any, *, result: Any = None, error: dict[str, Any] | None = None) -> dict[str, Any]:
        if error is not None:
            payload = {
                "protocol": PROTOCOL,
                "version": VERSION,
                "id": request_id,
                "ok": False,
                "error": error,
            }
        else:
            payload = {
                "protocol": PROTOCOL,
                "version": VERSION,
                "id": request_id,
                "ok": True,
                "result": result,
            }
        return _json_value(payload)

    def handle(self, request: Any) -> dict[str, Any]:
        """Handle a JSON-compatible request and return one JSON-compatible response."""
        if not isinstance(request, dict):
            return self._response(None, error={"code": "invalid_request", "message": "Request must be a JSON object."})

        request_id = request.get("id")
        if not isinstance(request_id, (str, int)) or isinstance(request_id, bool):
            return self._response(None, error={"code": "invalid_request", "message": "Request id must be a string or integer."})
        if request.get("protocol") != PROTOCOL:
            return self._response(request_id, error={"code": "unsupported_protocol", "message": f"Expected protocol {PROTOCOL!r}."})
        if request.get("version") != VERSION:
            return self._response(request_id, error={"code": "unsupported_version", "message": f"Expected protocol version {VERSION!r}."})
        unknown_request_keys = sorted(set(request) - {"protocol", "version", "id", "method", "params"})
        if unknown_request_keys:
            return self._response(request_id, error={"code": "invalid_request", "message": f"Unknown request fields: {unknown_request_keys}."})

        method = request.get("method")
        if "params" not in request:
            return self._response(request_id, error={"code": "invalid_request", "message": "Request requires a params object."})
        params = request["params"]
        if method not in METHODS:
            return self._response(request_id, error={"code": "unknown_method", "message": f"Unsupported method {method!r}."})
        if not isinstance(params, dict):
            return self._response(request_id, error={"code": "invalid_params", "message": "params must be a JSON object."})
        if method == "computer.describe" and params:
            return self._response(request_id, error={"code": "invalid_params", "message": "computer.describe accepts an empty params object."})
        if method == "computer.observe":
            allowed = {"app", "light", "include_screenshot"}
            unknown = sorted(set(params) - allowed)
            if unknown:
                return self._response(request_id, error={"code": "invalid_params", "message": f"Unknown computer.observe parameters: {unknown}."})
            for flag in ("light", "include_screenshot"):
                if flag in params and not isinstance(params[flag], bool):
                    return self._response(request_id, error={"code": "invalid_params", "message": f"computer.observe {flag} must be a boolean."})
            if "app" in params and not isinstance(params["app"], (str, dict)):
                return self._response(request_id, error={"code": "invalid_params", "message": "computer.observe app must be a registered name or inline profile."})
        if method == "computer.perform":
            allowed = {
                "task", "session_id", "append_actions", "max_actions", "keep_open",
                "finish", "cancel", "expected_observation_id", "include_screenshot",
            }
            unknown = sorted(set(params) - allowed)
            if unknown:
                return self._response(request_id, error={"code": "invalid_params", "message": f"Unknown computer.perform parameters: {unknown}."})
            if ("task" in params) == ("session_id" in params):
                return self._response(request_id, error={"code": "invalid_params", "message": "Provide either a task to start or a session_id to continue."})
            if "task" in params and not isinstance(params["task"], dict):
                return self._response(request_id, error={"code": "invalid_params", "message": "task must be an object."})
            if "task" in params and "append_actions" in params:
                return self._response(request_id, error={"code": "invalid_params", "message": "append_actions is only valid when continuing a session."})
            if "session_id" in params and not isinstance(params["session_id"], str):
                return self._response(request_id, error={"code": "invalid_params", "message": "session_id must be a string."})
            if "append_actions" in params and not isinstance(params["append_actions"], list):
                return self._response(request_id, error={"code": "invalid_params", "message": "append_actions must be an array."})
            if "max_actions" in params:
                count = params["max_actions"]
                if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                    return self._response(request_id, error={"code": "invalid_params", "message": "max_actions must be a non-negative integer."})
            for flag in ("keep_open", "finish", "cancel", "include_screenshot"):
                if flag in params and not isinstance(params[flag], bool):
                    return self._response(request_id, error={"code": "invalid_params", "message": f"{flag} must be a boolean."})
            if (params.get("finish") and params.get("keep_open")) or (params.get("cancel") and (params.get("finish") or params.get("keep_open"))):
                return self._response(request_id, error={"code": "invalid_params", "message": "cancel, finish, and keep_open have conflicting values."})
            if params.get("cancel") and "task" in params:
                return self._response(request_id, error={"code": "invalid_params", "message": "cancel can only be used with an active session_id."})
            expected = params.get("expected_observation_id")
            if expected is not None and not isinstance(expected, str):
                return self._response(request_id, error={"code": "invalid_params", "message": "expected_observation_id must be a string."})
            if "session_id" in params and "append_actions" in params:  # noqa: SIM102
                if any(not isinstance(action, dict) for action in params["append_actions"]):
                    return self._response(request_id, error={"code": "invalid_params", "message": "Every appended action must be an object."})
            if method == "computer.perform":
                return self._perform(request_id, params)

        tool_result = self.bridge.call(method, params)
        structured = tool_result.get("structuredContent", {})
        if tool_result.get("isError"):
            details = _json_value(structured)
            error: dict[str, Any] = {
                "code": str(details.get("error", "tool_error")) if isinstance(details, dict) else "tool_error",
                "message": str(details.get("message", "The computer-use call failed.")) if isinstance(details, dict) else "The computer-use call failed.",
                "details": details,
            }
            hint = details.get("hint") if isinstance(details, dict) else None
            if hint:
                error["hint"] = str(hint)
            return self._response(request_id, error=error)

        result = _json_value(structured)
        if method == "computer.describe" and isinstance(result, dict):
            result["plugin_interface"] = {
                "transport_options": ["direct Python call", "JSON Lines over stdin/stdout", "host-managed MCP wrapper"],
                "json_lines_command": "python -m office_cua.plugin_stdio",
                "methods": METHODS,
                "capabilities": {
                    "inline_app_profiles": True,
                    "json_screenshot_observations": True,
                    "stale_observation_guard": True,
                    "visible_input_with_trace_capture": True,
                    "chunked_task_sessions": True,
                    "single_active_desktop_session": True,
                },
                "task_runner": {
                    "description": "Validates task JSON, executes visible UI actions, captures a trajectory, and returns progress or a final summary.",
                    "chunking": "computer.perform accepts max_actions, session_id, append_actions, keep_open, and finish.",
                },
                "request_schema": REQUEST_SCHEMA,
                "response_schema": RESPONSE_SCHEMA,
                "task_schema": TASK_SCHEMA,
                "app_profile_schema": APP_PROFILE_SCHEMA,
                "common_action_fields": sorted(COMMON_KEYS),
                "tool_schemas": self.bridge.tools(),
            }
        return self._response(request_id, result=result)

    def _freshness_error(self, request_id: Any, app: Any, expected: str) -> dict[str, Any] | None:
        observed = self.bridge.call("computer.observe", {"app": app})
        details = observed.get("structuredContent", {})
        if observed.get("isError"):
            return self._response(request_id, error={
                "code": str(details.get("error", "observation_failed")),
                "message": str(details.get("message", "Could not check the current app state.")),
                "hint": str(details.get("hint", "")),
                "details": _json_value(details),
            })
        current = details.get("observation_id") if isinstance(details, dict) else None
        if current != expected:
            return self._response(request_id, error={
                "code": "stale_observation",
                "message": "The app changed since the supplied observation.",
                "hint": "Observe again, then continue with the fresh observation_id.",
                "details": {"expected_observation_id": expected, "current_observation_id": current},
            })
        return None

    def _perform(self, request_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        starting = "task" in params
        if starting:
            if self._session is not None:
                return self._response(request_id, error={
                    "code": "task_session_busy",
                    "message": "A task session is already active on this desktop.",
                    "hint": "Continue it with its session_id or finish it before starting another task.",
                })
            task = _json_value(params["task"])
            try:
                for warning in validate_task(task):
                    self.bridge.runner.log.warning(warning)
            except Exception as exc:  # noqa: BLE001
                return self._response(request_id, error={
                    "code": type(exc).__name__,
                    "message": str(exc),
                    "hint": str(getattr(exc, "hint", "")),
                })
            expected = params.get("expected_observation_id")
            if expected:
                freshness_error = self._freshness_error(request_id, task.get("app") or self.bridge.runner.default_app, expected)
                if freshness_error:
                    return freshness_error
            try:
                run_dir = self.bridge.runner.start_task(task)
            except Exception as exc:  # noqa: BLE001
                return self._response(request_id, error={
                    "code": type(exc).__name__,
                    "message": str(exc),
                    "hint": str(getattr(exc, "hint", "")),
                })
            session_id = uuid.uuid4().hex
            self._session = {
                "session_id": session_id,
                "task": task,
                "next_action": 0,
                "run_directory": str(run_dir),
            }
        else:
            session_id = params["session_id"]
            if self._session is None or self._session["session_id"] != session_id:
                return self._response(request_id, error={
                    "code": "unknown_session",
                    "message": "No active task session matches this session_id.",
                    "hint": "Start a task with computer.perform and keep the JSON Lines process alive between chunks.",
                })
            task = self._session["task"]
            if params.get("cancel"):
                cancelled_actions = int(self._session.get("next_action", 0))
                run_dir = self.bridge.runner.finish_task("aborted", reason="caller_cancelled")
                self._session = None
                summary_path = Path(run_dir) / "summary.json"
                summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
                observation_result = self.bridge.call("computer.observe", {
                    "app": task.get("app") or self.bridge.runner.default_app,
                    "include_screenshot": bool(params.get("include_screenshot", False)),
                })
                return self._response(request_id, result={
                    "ok": True,
                    "status": "aborted",
                    "complete": True,
                    "task_id": task["task_id"],
                    "session_id": session_id,
                    "run_directory": str(run_dir),
                    "summary": summary,
                    **_step_state(task, cancelled_actions, "aborted"),
                    **_state_fields(observation_result),
                })
            expected = params.get("expected_observation_id")
            if expected:
                freshness_error = self._freshness_error(request_id, task.get("app") or self.bridge.runner.default_app, expected)
                if freshness_error:
                    return freshness_error
            appended = params.get("append_actions", [])
            if appended:
                candidate = copy.deepcopy(task)
                candidate["actions"].extend(appended)
                try:
                    for warning in validate_task(candidate):
                        self.bridge.runner.log.warning(warning)
                except Exception as exc:  # noqa: BLE001
                    return self._response(request_id, error={
                        "code": type(exc).__name__,
                        "message": str(exc),
                        "hint": str(getattr(exc, "hint", "")),
                    })
                task["actions"] = candidate["actions"]

        next_action = int(self._session["next_action"])
        total_actions = len(task["actions"])
        available = max(0, total_actions - next_action)
        limit = params.get("max_actions", available)
        end_action = min(total_actions, next_action + limit)
        if params.get("finish") and end_action < total_actions:
            return self._response(request_id, error={
                "code": "actions_remaining",
                "message": "The task cannot finish while queued actions remain.",
                "details": {"next_action": next_action, "total_actions": total_actions},
            })

        try:
            self.bridge.runner.run_actions(task["actions"][next_action:end_action])
        except Exception as exc:  # noqa: BLE001
            run_dir = self.bridge.runner.recorder.run_dir
            try:
                self.bridge.runner.finish_task(
                    "failed",
                    error=f"{type(exc).__name__}: {exc}",
                    traceback=traceback.format_exc()[-4000:],
                )
            finally:
                self._session = None
            error_payload = {
                "code": type(exc).__name__,
                "message": str(exc),
                "hint": str(getattr(exc, "hint", "")),
                "details": {
                    "run_directory": str(run_dir) if run_dir else None,
                    **_step_state(task, next_action, "failed"),
                    "failed_at_action_index": next_action + 1,
                    "next_step": {
                        "type": "computer.observe",
                        "label": "Inspect current state and the failed step before retrying.",
                    },
                },
            }
            observed = self.bridge.call("computer.observe", {
                "app": task.get("app") or self.bridge.runner.default_app,
                "include_screenshot": bool(params.get("include_screenshot", False)),
            })
            error_payload["details"].update(_state_fields(observed))
            return self._response(request_id, error=error_payload)

        self._session["next_action"] = end_action
        remaining = total_actions - end_action
        complete = bool(params.get("finish")) or (remaining == 0 and not params.get("keep_open", False))
        run_dir = self._session["run_directory"]
        if complete:
            try:
                status = "partial" if self.bridge.runner.recovered_failures else "complete"
                extra = (
                    {"recovered_failures": self.bridge.runner.recovered_failures}
                    if self.bridge.runner.recovered_failures else {}
                )
                finished_dir = self.bridge.runner.finish_task(status, **extra)
                summary_path = Path(finished_dir) / "summary.json"
                summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
            except Exception as exc:  # noqa: BLE001
                return self._response(request_id, error={
                    "code": "task_finalize_failed",
                    "message": str(exc),
                    "details": {"run_directory": run_dir},
                })
            finally:
                self._session = None
            observation_result = self.bridge.call("computer.observe", {
                "app": task.get("app") or self.bridge.runner.default_app,
                "include_screenshot": bool(params.get("include_screenshot", False)),
            })
            return self._response(request_id, result={
                "ok": summary.get("status") == "complete",
                "status": summary.get("status", "complete"),
                "complete": summary.get("status") == "complete",
                "task_id": task["task_id"],
                "session_id": session_id,
                "run_directory": run_dir,
                "summary": summary,
                **_step_state(task, end_action, summary.get("status", "complete")),
                **_state_fields(observation_result),
            })

        observation_result = self.bridge.call("computer.observe", {
            "app": task.get("app") or self.bridge.runner.default_app,
            "include_screenshot": bool(params.get("include_screenshot", False)),
        })
        observation = observation_result.get("structuredContent", {})
        result = {
            "ok": True,
            "status": "in_progress",
            "complete": False,
            "task_id": task["task_id"],
            "session_id": session_id,
            "next_action": end_action,
            "total_actions": total_actions,
            "remaining_actions": remaining,
            "run_directory": run_dir,
            **_step_state(task, end_action, "in_progress"),
        }
        if observation_result.get("isError"):
            result["observation_error"] = _json_value(observation)
        else:
            result.update(_state_fields(observation_result))
            result["observation"] = observation.get("observation")
        return self._response(request_id, result=result)

    def handle_json(self, raw: str) -> str:
        """Parse one request string and serialize one response string."""
        try:
            request = json.loads(raw)
        except (json.JSONDecodeError, TypeError) as exc:
            return json.dumps(
                self._response(None, error={"code": "invalid_json", "message": str(exc)}),
                ensure_ascii=True,
                separators=(",", ":"),
            )
        return json.dumps(self.handle(request), ensure_ascii=True, separators=(",", ":"))


def create_default_plugin(
    *,
    trace_root: str | None = None,
    dataset_root: str | None = None,
    default_app: str = "generic",
) -> ComputerUsePlugin:
    """Build a local plugin instance with the standard runner and trace folder."""
    from pathlib import Path

    from .config import RunnerConfig
    from .runner import Runner

    resolved_root = trace_root or dataset_root
    config = RunnerConfig(dataset_root=Path(resolved_root) if resolved_root else Path.cwd() / "trace")
    return ComputerUsePlugin(ACIPToolBridge(Runner(config=config, default_app=default_app)))
