"""Built-in actions that work in every app. Each handler is small: it reads its keys and calls a
runner primitive, and every primitive records its own steps, so macros stay fully traceable."""

from __future__ import annotations

from typing import Any

from .errors import TargetNotFound, TaskValidationError, is_fatal
from .registry import register_action

_CLICK_KEYS = (
    "anchor", "candidates", "selected", "tool", "value", "is_editable", "expect_timeout",
    "scroll_to_find", "scroll_target", "fallback_point",
)


def _click_args(action: dict[str, Any], *, is_editable_default: bool = False) -> dict[str, Any]:
    return dict(  # noqa: C408
        anchor=action.get("anchor", "center"),
        label=action.get("label"),
        candidates=action.get("candidates"),
        selected=action.get("selected"),
        tool=action.get("tool"),
        value=action.get("value"),
        is_editable=bool(action.get("is_editable", is_editable_default)),
        expect=action.get("expect"),
        expect_timeout=action.get("expect_timeout"),
        scroll_to_find=bool(action.get("scroll_to_find", False)),
        scroll_target=action.get("scroll_target"),
        fallback_point=action.get("fallback_point"),
        timeout=action.get("timeout"),
        wait=action.get("wait"),
    )


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


# ---------------------------------------------------------------- pointer actions
@register_action("click", required=("target",), optional=_CLICK_KEYS + ("button", "count"),
                 description="Left click a target (name query, pixels, relative or window point).")
def _click(r: Any, a: dict[str, Any]) -> None:
    r.click(a["target"], button=a.get("button", "left"), count=int(a.get("count", 1)), **_click_args(a))


@register_action("double_click", required=("target",), optional=_CLICK_KEYS,
                 description="Double click a target (editable by default).")
def _double_click(r: Any, a: dict[str, Any]) -> None:
    r.click(a["target"], count=2, **_click_args(a, is_editable_default=True))


@register_action("right_click", required=("target",), optional=_CLICK_KEYS,
                 description="Right click a target.")
def _right_click(r: Any, a: dict[str, Any]) -> None:
    r.click(a["target"], button="right", **_click_args(a))


@register_action("hover", required=("target",), aliases=("move_mouse",), description="Move the pointer onto a target.")
def _hover(r: Any, a: dict[str, Any]) -> None:
    r.hover(a["target"], label=a.get("label"))


@register_action("drag", required=("start", "end"), optional=("margin", "geometry"),
                 description="Press at start, move, release at end.")
def _drag(r: Any, a: dict[str, Any]) -> None:
    r.drag(a["start"], a["end"], label=a.get("label"), margin=a.get("margin"), geometry=a.get("geometry"))


@register_action("scroll", optional=("target", "x", "y", "amount"),
                 description="Mouse wheel; negative amount scrolls down. Defaults to the window centre.")
def _scroll(r: Any, a: dict[str, Any]) -> None:
    r.scroll(int(a.get("amount", -3)), target=a.get("target"), x=a.get("x"), y=a.get("y"), label=a.get("label"))


# ------------------------------------------------------------------ keyboard
@register_action("type", required=("value",), optional=("target", "tool", "is_editable", "replace_existing"),
                 description="Focus target if provided, then type the value (replace_existing=false to append).")
def _type(r: Any, a: dict[str, Any]) -> None:
    if a.get("target") is not None:
        r.click(a["target"], label=a.get("label") or "Focus target before typing")
    r.type_text(str(a["value"]), str(a.get("tool", "tool_text_generation")),
                is_editable=bool(a.get("is_editable", True)),
                replace_existing=bool(a.get("replace_existing", True)),
                label=a.get("label"), wait=a.get("wait"))


@register_action("key", required=("key",), aliases=("press_key",),
                 description="Press a key or shortcut (for example enter, ctrl+l, alt+f4).")
def _key(r: Any, a: dict[str, Any]) -> None:
    r.press_key(str(a["key"]), label=a.get("label"), wait=a.get("wait"))


# ---------------------------------------------------------------- waiting/checks
@register_action("wait", optional=("seconds",), description="Do nothing for a while (recorded).")
def _wait(r: Any, a: dict[str, Any]) -> None:
    r.wait_seconds(float(a.get("seconds", 0.5)), str(a.get("label", "Wait")))


@register_action("wait_for", required=("condition",), optional=("soft",),
                 description="Recorded wait until a screen condition holds.")
def _wait_for(r: Any, a: dict[str, Any]) -> None:
    r.wait_for(a["condition"], a.get("timeout"), label=str(a.get("label", "Wait for the screen")),
               soft=bool(a.get("soft", False)))


@register_action("assert", required=("condition",), aliases=("verify",),
                 description="Fail the run unless a screen condition holds (not recorded as a step).")
def _assert(r: Any, a: dict[str, Any]) -> None:
    r.conditions.wait(a["condition"], a.get("timeout"), label=str(a.get("label", "Assertion")), soft=False)


@register_action("checkpoint", description="Record a step with no input: a labelled screenshot + observation.")
def _checkpoint(r: Any, a: dict[str, Any]) -> None:
    r._perform({"type": "checkpoint", "label": a.get("label", "Checkpoint")}, lambda: None, wait=0)


# -------------------------------------------------------------------- windows/apps
@register_action("focus_window", optional=("app",), description="Bring an app's window to the front.")
def _focus_window(r: Any, a: dict[str, Any]) -> None:
    adapter = r.app(a["app"]) if a.get("app") else r.adapter
    if adapter.find_window(r) is None:
        raise TargetNotFound(f"No open window for {adapter.display_name}.")
    adapter.focus(r, record=True)


@register_action(
    "set_window_state",
    required=("state",),
    optional=("app",),
    aliases=("window_state",),
    description="Set an open window's state to 'maximized', 'minimized', or 'normal' (restore).",
)
def _set_window_state(r: Any, a: dict[str, Any]) -> None:
    from . import winapi

    state_map = {"maximized": 3, "maximize": 3, "minimized": 6, "minimize": 6, "normal": 9, "restore": 9}
    raw_state = str(a.get("state", "")).strip().casefold()
    if raw_state not in state_map:
        raise TaskValidationError(f"Unsupported window state {a.get('state')!r}; use 'maximized', 'minimized', or 'normal'.")
    adapter = r.app(a["app"]) if a.get("app") else r.adapter
    window = adapter.find_window(r)
    if window is None:
        raise TargetNotFound(f"No open window for {adapter.display_name}.")
    hwnd = int(getattr(window, "NativeWindowHandle", 0) or 0)
    winapi.show_window(hwnd, state_map[raw_state])


@register_action("open_app", optional=("app", "strategies"),
                 description="Open an app like a person: Start menu, type its name, click the result.")
def _open_app(r: Any, a: dict[str, Any]) -> None:
    adapter = r.use_app(a["app"]) if a.get("app") else r.adapter
    r.open_app(adapter, strategies=a.get("strategies"), timeout=a.get("timeout"))


@register_action("use_app", required=("app",), description="Make another app the target of the next actions.")
def _use_app(r: Any, a: dict[str, Any]) -> None:
    adapter = r.use_app(a["app"])
    adapter.window = adapter.find_window(r)


@register_action("close_window", description="Click the Close button of the front window.")
def _close_window(r: Any, a: dict[str, Any]) -> None:
    window = r.adapter.window or r.adapter.find_window(r)
    r.click(
        {"any_of": r.labels("close"), "role": "button", "scope": "foreground", "prefer": {"region": "top_right"}},
        label=a.get("label", "Close the window"),
    )
    r.sleep(0.5)
    remaining = r.adapter.find_window(r)
    if window is not None and remaining is not None and r.uia.same(window, remaining):
        raise TargetNotFound(f"{r.adapter.display_name} window remained open after close.")
    r.adapter.window = None


@register_action("launch_process", optional=("command", "uri"),
                 description="NON-human fallback: start a program/URI. Needs Policy.allow_nonhuman_fallbacks.")
def _launch_process(r: Any, a: dict[str, Any]) -> None:
    r.launch_process(command=a.get("command"), uri=a.get("uri"), label=a.get("label"))


# ------------------------------------------------------------------- controls
@register_action("select_option", required=("target", "option"), optional=("scroll_to_find", "expect_timeout"),
                 description="Open a combo box and choose an entry by name.")
def _select_option(r: Any, a: dict[str, Any]) -> None:
    r.click(a["target"], label=a.get("label") or "Open the drop-down", wait=a.get("wait"))
    option = a["option"]
    query = option if isinstance(option, dict) else {"any_of": _as_list(option), "role": "listitem"}
    r.click(query, label=f"Choose {option if not isinstance(option, dict) else 'the option'}",
            scroll_to_find=bool(a.get("scroll_to_find", True)), expect=a.get("expect"),
            expect_timeout=a.get("expect_timeout"))


@register_action("toggle", required=("target", "state"), optional=("expect_timeout",),
                 description="Make a switch/check box 'on' or 'off'; clicks only when it is not already.")
def _toggle(r: Any, a: dict[str, Any]) -> None:
    wanted = str(a["state"]).casefold()
    if wanted not in ("on", "off"):
        raise TaskValidationError("toggle.state must be 'on' or 'off'")
    match = r.locator.resolve(a["target"], timeout=a.get("timeout"))
    current = r.uia.toggle_state(match.control)
    if current == wanted:
        r.log.info("%s is already %s; nothing to click", match.name, wanted)
        return
    expect = {"toggle": {"target": a["target"], "state": wanted}} if current is not None else None
    r.click(a["target"], label=a.get("label") or f"Turn {match.name} {wanted}", expect=expect,
            expect_timeout=a.get("expect_timeout"))


@register_action(
    "pick_tile",
    optional=("container", "names", "regex", "index", "avoid_selected", "fallback", "roles", "min_size",
              "tool", "expect_selected", "theme_value"),
    description="Click one tile of a gallery (themes, templates...) by name; records every candidate tile.",
)
def _pick_tile(r: Any, a: dict[str, Any]) -> None:
    kwargs: dict[str, Any] = {}
    for key in ("roles", "min_size", "tool", "theme_value"):
        if key in a:
            kwargs[key] = a[key]
    r.pick_tile(
        container=a.get("container"), names=_as_list(a.get("names")), regex=_as_list(a.get("regex")),
        index=a.get("index"), avoid_selected=bool(a.get("avoid_selected", False)),
        fallback=str(a.get("fallback", "first_unselected")), label=a.get("label"),
        expect_selected=bool(a.get("expect_selected", True)), timeout=a.get("timeout"),
        wait=float(a.get("wait", 0.7)), **kwargs,
    )


# --------------------------------------------------------------------- flow control
@register_action("sequence", required=("actions",), nested=("actions",), description="Run a list of actions.")
def _sequence(r: Any, a: dict[str, Any]) -> None:
    r.run_actions(a["actions"])


@register_action("repeat", required=("actions",), optional=("count", "until"), nested=("actions",),
                 description="Run actions count times, or until a condition holds.")
def _repeat(r: Any, a: dict[str, Any]) -> None:
    for _ in range(max(1, int(a.get("count", 1)))):
        if a.get("until") is not None and r.conditions.holds(a["until"]):
            return
        r.run_actions(a["actions"])


@register_action("try", required=("actions",), nested=("actions", "else_actions"),
                 description="Run actions; if one fails run else_actions instead of aborting.")
def _try(r: Any, a: dict[str, Any]) -> None:
    try:
        r.run_actions(a["actions"])
    except Exception as exc:
        if is_fatal(exc):
            raise
        r.log.warning("try-block failed (%s); running else_actions", exc)
        r.run_actions(a.get("else_actions", []))


@register_action("if", required=("condition",), optional=(), nested=("then", "else"),
                 description="Run 'then' when the condition holds on screen, otherwise 'else'.")
def _if(r: Any, a: dict[str, Any]) -> None:
    r.run_actions(a.get("then", []) if r.conditions.holds(a["condition"]) else a.get("else", []))
