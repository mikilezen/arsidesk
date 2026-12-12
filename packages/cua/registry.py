"""Action registry and task validation.

Actions are plain functions ``handler(runner, action_dict)`` registered by name. Apps add their own
(``new_slide`` for PowerPoint, ``settings_goto`` for Settings) with the same decorator, so supporting
a new app never means editing the runner:

    from uiagent import register_action

    @register_action("my_action", required=("target",), description="...")
    def my_action(runner, action):
        runner.click(action["target"], label="...")
"""

from __future__ import annotations

import difflib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from .errors import TaskValidationError, UnknownActionError
from .locator import Query, is_point_query

#: Keys every action may carry in addition to its own.
COMMON_KEYS = frozenset({
    "type", "label", "comment", "on_fail", "optional", "expect", "expect_timeout", "when", "timeout",
    "observe", "wait",
})

#: Keys that hold a target (checked with the same parser the locator uses).
_TARGET_KEYS = ("target", "start", "end", "container", "opener", "within", "tab_target", "gallery_target",
                "theme_target", "file_target", "save_as_target", "browse_target", "filename_target",
                "save_button_target")


@dataclass
class ActionSpec:
    name: str
    handler: Callable[[Any, dict[str, Any]], None]
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    nested: tuple[str, ...] = ()   # keys that hold lists of actions
    description: str = ""
    app: str = ""                  # "" = works everywhere


_ACTIONS: dict[str, ActionSpec] = {}
_ALIASES: dict[str, str] = {}


def register_action(
    name: str,
    *,
    required: Iterable[str] = (),
    optional: Iterable[str] = (),
    aliases: Iterable[str] = (),
    nested: Iterable[str] = (),
    description: str = "",
    app: str = "",
) -> Callable[[Callable], Callable]:
    def decorator(handler: Callable) -> Callable:
        spec = ActionSpec(
            name=name, handler=handler, required=tuple(required), optional=tuple(optional),
            aliases=tuple(aliases), nested=tuple(nested), description=description or (handler.__doc__ or "").strip(),
            app=app,
        )
        _ACTIONS[name] = spec
        for alias in spec.aliases:
            _ALIASES[alias] = name
        return handler

    return decorator


def get_action(name: str) -> ActionSpec:
    key = _ALIASES.get(str(name).casefold(), str(name).casefold())
    spec = _ACTIONS.get(key)
    if spec is None:
        close = difflib.get_close_matches(key, list(_ACTIONS) + list(_ALIASES), n=3)
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        raise UnknownActionError(f"Unknown task action type: {name!r}.{hint}")
    return spec


def list_actions() -> list[ActionSpec]:
    return sorted(_ACTIONS.values(), key=lambda spec: (spec.app, spec.name))


def _check_target(value: Any, where: str, problems: list[str]) -> None:
    if value is None or is_point_query(value):
        return
    try:
        Query.parse(value)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{where}: {exc}")


def _validate_action(action: Any, where: str, problems: list[str], warnings: list[str]) -> None:
    if not isinstance(action, dict):
        problems.append(f"{where}: an action must be an object, got {type(action).__name__}")
        return
    if "type" not in action:
        problems.append(f"{where}: missing 'type'")
        return
    try:
        spec = get_action(action["type"])
    except UnknownActionError as exc:
        problems.append(f"{where}: {exc}")
        return
    for key in spec.required:
        if key not in action:
            problems.append(f"{where} ({spec.name}): missing required key {key!r}")
    allowed = set(spec.required) | set(spec.optional) | set(spec.nested) | COMMON_KEYS | set(_TARGET_KEYS)
    for key in action:
        if key not in allowed:
            warnings.append(f"{where} ({spec.name}): unknown key {key!r} (ignored)")
    for key in _TARGET_KEYS:
        if key in action:
            _check_target(action[key], f"{where}.{key}", problems)
    for key in ("expect", "when"):
        if key in action and not isinstance(action[key], (dict, str, list)):
            problems.append(f"{where}.{key}: must be a condition object")
    for key in spec.nested + ("on_fail",):
        nested = action.get(key)
        if isinstance(nested, list):
            for index, child in enumerate(nested):
                _validate_action(child, f"{where}.{key}[{index}]", problems, warnings)


def validate_task(task: Any) -> list[str]:
    """Check a task dict. Raises TaskValidationError with every problem found; returns warnings."""
    problems: list[str] = []
    warnings: list[str] = []
    if not isinstance(task, dict):
        raise TaskValidationError("A task must be a dict with task_id, goal and actions.")
    for key in ("task_id", "goal", "app", "values", "actions"):
        if key not in task:
            problems.append(f"task: missing {key!r}")
    if "actions" in task and not isinstance(task["actions"], list):
        problems.append("task.actions must be a list")
    if "values" in task and not isinstance(task["values"], dict):
        problems.append("task.values must be an object")
    if isinstance(task.get("actions"), list):
        if not task["actions"]:
            warnings.append("task.actions is empty")
        for index, action in enumerate(task["actions"]):
            _validate_action(action, f"actions[{index}]", problems, warnings)
    app = task.get("app")
    if isinstance(app, str):
        from .apps import app_names

        if app.casefold() not in app_names():
            problems.append(f"task.app: unknown app {app!r}. Known: {', '.join(sorted(app_names()))}")
    elif isinstance(app, dict):
        from .apps import app_names

        if not any(str(app.get(key, "")).strip() for key in ("name", "display_name", "base")):
            problems.append("task.app: an inline profile needs a non-empty name, display_name, or base")
        base = app.get("base")
        if base and str(base).casefold() not in app_names():
            problems.append(f"task.app.base: unknown app profile {base!r}")
        if "window_spec" in app and not isinstance(app["window_spec"], dict):
            problems.append("task.app.window_spec: must be an object")
    elif app is not None:
        problems.append("task.app: must be a registered name or an inline app profile object")
    if problems:
        raise TaskValidationError("Task is not valid:\n  - " + "\n  - ".join(problems))
    return warnings
