"""Conditions describe what must be true on screen. They power ``wait_for``, ``assert``, the
``expect`` key on any action, and the ``when`` guard that skips an action.

A condition is a dict whose keys are all checked (AND). Supported keys:

    exists / not_exists   target query
    selected / not_selected   target query (list items, tabs, radio buttons)
    toggle                {"target": <query>, "state": "on" | "off"}
    window_title          "text" or {"regex": "..."}   (foreground window)
    app_window            app name      (that app has an open window)
    foreground_app        app name      (that app's window is in front)
    visual_change         {"region": "window"|"screen"|[l,t,r,b], "min_delta": 6, "direction": "any|darker|lighter"}
    any_of / all_of       list of conditions
    not                   one condition

A bare string or list is shorthand for ``{"exists": ...}``.
"""

from __future__ import annotations

import re
import time
from typing import Any

from .cursor import mean_luminance, to_gray_small
from .errors import TaskValidationError, VerificationFailed
from .locator import Query


def _label(query: Any) -> str:
    try:
        return Query.parse(query).describe()
    except Exception:  # noqa: BLE001
        return str(query)


class Conditions:
    def __init__(self, runner: Any):
        self.runner = runner

    @staticmethod
    def known_keys() -> list[str]:
        return sorted(name[3:] for name in dir(Conditions) if name.startswith("_c_"))

    def evaluate(self, cond: Any) -> tuple[bool, str]:
        if isinstance(cond, (str, list, tuple)):
            cond = {"exists": cond}
        if not isinstance(cond, dict):
            raise TaskValidationError(f"A condition must be a dict, string or list, got {type(cond).__name__}.")
        for key, value in cond.items():
            handler = getattr(self, f"_c_{key}", None)
            if handler is None:
                raise TaskValidationError(f"Unknown condition {key!r}. Known: {', '.join(self.known_keys())}")
            ok, detail = handler(value)
            if not ok:
                return False, detail
        return True, "ok"

    def holds(self, cond: Any) -> bool:
        try:
            return self.evaluate(cond)[0]
        except TaskValidationError:
            raise
        except Exception:  # noqa: BLE001
            return False

    def wait(self, cond: Any, timeout: Any = None, *, label: str = "", soft: bool = False) -> bool:
        runner = self.runner
        limit = runner.config.resolve_timeout if timeout is None else float(timeout)
        end = time.monotonic() + max(0.0, limit)
        last = "condition not met"
        while True:
            try:
                ok, detail = self.evaluate(cond)
            except TaskValidationError:
                raise
            except Exception as exc:  # noqa: BLE001
                ok, detail = False, f"{type(exc).__name__}: {exc}"
            if ok:
                return True
            last = detail
            if time.monotonic() >= end:
                break
            time.sleep(runner.config.poll_interval)
        if soft:
            runner.log.warning("%s not confirmed within %.1fs (%s); continuing", label or "Expectation", limit, last)
            return False
        raise VerificationFailed(
            f"{label or 'Expectation'} not met within {limit:.1f}s: {last}",
            hint="Check the element names with --dump-ui, or raise the timeout on this action.",
        )

    # ------------------------------------------------------------ condition keys
    def _c_exists(self, query: Any) -> tuple[bool, str]:
        found = self.runner.locator.find_once(query) is not None
        return found, f"expected to see {_label(query)}"

    def _c_not_exists(self, query: Any) -> tuple[bool, str]:
        gone = self.runner.locator.find_once(query) is None
        return gone, f"{_label(query)} is still visible"

    def _c_selected(self, query: Any) -> tuple[bool, str]:
        match = self.runner.locator.find_once(query, require_visible=False)
        if match is None:
            return False, f"{_label(query)} not found"
        return self.runner.uia.selected(match.control) is True, f"{match.name!r} is not selected"

    def _c_not_selected(self, query: Any) -> tuple[bool, str]:
        match = self.runner.locator.find_once(query, require_visible=False)
        if match is None:
            return False, f"{_label(query)} not found"
        return self.runner.uia.selected(match.control) is not True, f"{match.name!r} is selected"

    def _c_toggle(self, spec: dict[str, Any]) -> tuple[bool, str]:
        match = self.runner.locator.find_once(spec["target"], require_visible=False)
        if match is None:
            return False, f"{_label(spec['target'])} not found"
        state = self.runner.uia.toggle_state(match.control)
        wanted = str(spec.get("state", "on")).casefold()
        return state == wanted, f"{match.name!r} is {state}, wanted {wanted}"

    def _c_window_title(self, value: Any) -> tuple[bool, str]:
        runner = self.runner
        window = runner.uia.foreground_window() or runner.adapter.window
        title = runner.uia.text(window, "Name") if window is not None else ""
        if isinstance(value, dict):
            ok = re.search(str(value.get("regex", "")), title, re.IGNORECASE) is not None
        else:
            ok = str(value).casefold() in title.casefold()
        return ok, f"window title is {title!r}"

    def _c_app_window(self, name: str) -> tuple[bool, str]:
        adapter = self.runner.app(name)
        return adapter.find_window(self.runner) is not None, f"no open window for app {name!r}"

    def _c_foreground_app(self, name: str) -> tuple[bool, str]:
        adapter = self.runner.app(name)
        return adapter.is_foreground(self.runner), f"app {name!r} is not in front"

    def _c_visual_change(self, spec: Any) -> tuple[bool, str]:
        runner = self.runner
        spec = spec if isinstance(spec, dict) else {}
        baseline = runner.recorder.baseline
        if baseline is None:
            return False, "no baseline screenshot to compare with"
        region = spec.get("region", "window")
        box = None
        if region == "window":
            try:
                box = runner.window_box()
            except Exception:  # noqa: BLE001
                box = None
        elif isinstance(region, (list, tuple)) and len(region) == 4:
            box = [int(v) for v in region]
        current = runner.recorder.capture()
        if current is None:
            return False, "screenshot unavailable"
        before = mean_luminance(baseline, box)
        after = mean_luminance(to_gray_small(current), box)
        delta = after - before
        needed = float(spec.get("min_delta", 6.0))
        direction = str(spec.get("direction", "any")).casefold()
        if direction == "darker":
            ok = delta <= -needed
        elif direction == "lighter":
            ok = delta >= needed
        else:
            ok = abs(delta) >= needed
        return ok, f"brightness changed by {delta:+.1f} (needed {direction} {needed})"

    def _c_any_of(self, items: list[Any]) -> tuple[bool, str]:
        results = [self.evaluate(item) for item in items]
        return any(ok for ok, _ in results), "none matched: " + "; ".join(detail for _, detail in results)

    def _c_all_of(self, items: list[Any]) -> tuple[bool, str]:
        for item in items:
            ok, detail = self.evaluate(item)
            if not ok:
                return False, detail
        return True, "ok"

    def _c_not(self, item: Any) -> tuple[bool, str]:
        ok, _detail = self.evaluate(item)
        return (not ok), "the negated condition was true"
