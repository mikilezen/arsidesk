"""The runner: executes visible mouse and keyboard actions and records every step."""

from __future__ import annotations

import copy
import ctypes
import logging
import os
import re
import subprocess
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from . import winapi
from .conditions import Conditions
from .config import Policy, RunnerConfig
from .errors import (
    AutomationError, PlatformError, PolicyViolation, TargetNotFound, TaskValidationError,
    VerificationFailed, WindowNotFound, StopRequested, is_fatal,
)
from .geometry import box_center, box_valid, denormalize, reading_order
from .input_driver import InputDriver
from .locator import Locator, Query, is_point_query
from .recorder import Recorder
from .registry import get_action, validate_task
from .uia import UIA

_TEMPLATE = re.compile(r"\{\{\s*([\w.\-]+)\s*\}\}")


class Runner:
    """Run task dicts against any Windows app that has an adapter.

    ``Runner(dataset_root=...)`` is enough to start. Tasks without an ``app`` key use ``default_app``.
    """

    default_app = "generic"

    def __init__(
        self,
        *,
        dataset_root: Any = "dataset",
        typing_interval: float = 0.035,
        wait_timeout: float = 15.0,
        config: Optional[RunnerConfig] = None,
        policy: Optional[Policy] = None,
        human_input_cls: Any = None,
        uia: Optional[UIA] = None,
        default_app: Optional[str] = None,
    ):
        if os.name != "nt" and uia is None:
            raise OSError("Windows UI automation requires Windows.")
        self.config = config or RunnerConfig(
            dataset_root=Path(dataset_root), typing_interval=typing_interval, wait_timeout=wait_timeout
        )
        if policy is not None:
            self.config.policy = policy
        self.policy = self.config.policy
        self.log = self._setup_logging()
        self.dpi_mode = winapi.enable_dpi_awareness()
        self.stop_file = Path(os.getenv("OFFICE_CUA_STOP_FILE", ".office_cua_stop"))
        self.stop_file = self.stop_file if self.stop_file.is_absolute() else Path.cwd() / self.stop_file
        self.input = InputDriver(
            self.config.typing_interval,
            human_input_cls,
            self.policy,
            stop_check=self._check_stop,
        )
        for note in self.input.notes:
            self.log.warning(note)
        self.uia = uia or UIA()
        self.locator = Locator(self)
        self.conditions = Conditions(self)
        self.recorder = Recorder(self)
        self.adapters: Dict[str, Any] = {}
        self.adapter: Any = None
        self.task_id = ""
        self.goal = ""
        self.task_values: Dict[str, Any] = {}
        self.step_number = 0
        self.recovered_failures: List[Dict[str, Any]] = []
        self._observe_override: Optional[str] = None
        if default_app:
            self.default_app = default_app
        self.use_app(self.default_app)

    # ------------------------------------------------------------------ setup
    def _setup_logging(self) -> logging.Logger:
        log = logging.getLogger("uiagent")
        log.setLevel(getattr(logging, str(self.config.log_level).upper(), logging.INFO))
        if not any(getattr(handler, "_uiagent_console", False) for handler in log.handlers):
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
            handler._uiagent_console = True  # type: ignore[attr-defined]
            log.addHandler(handler)
        log.propagate = False
        return log

    def app(self, name_or_spec: Any) -> Any:
        """The adapter for an app name (or an inline spec dict), created on first use."""
        from .apps import create_app

        key = str(
            (name_or_spec.get("name") or name_or_spec.get("display_name") or "custom")
            if isinstance(name_or_spec, dict) else name_or_spec
        ).casefold()
        adapter = self.adapters.get(key)
        if adapter is None:
            adapter = create_app(name_or_spec)
            self.adapters[key] = adapter
            self.adapters[adapter.name] = adapter
        return adapter

    def use_app(self, name_or_spec: Any) -> Any:
        self.adapter = self.app(name_or_spec)
        return self.adapter

    def labels(self, key: str) -> List[str]:
        return self.config.labels(key)

    def sleep(self, seconds: float) -> None:
        delay = max(0.0, float(seconds)) * self.config.time_scale
        end = time.monotonic() + delay
        while time.monotonic() < end:
            self._check_stop()
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))

    def _check_stop(self) -> None:
        try:
            escape_down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
        except Exception:
            escape_down = False
        if escape_down:
            raise StopRequested(
                "The operator pressed Escape.",
                hint="No more queued desktop actions will execute.",
            )
        if self.stop_file.exists():
            try:
                self.stop_file.unlink()
            except OSError:
                pass
            raise StopRequested(
                "The operator requested an immediate stop.",
                hint="No more queued desktop actions will execute.",
            )

    def clear_stop(self) -> None:
        try:
            self.stop_file.unlink(missing_ok=True)
        except OSError:
            pass

    # ---------------------------------------------------------------- windows
    def active_window(self) -> Any:
        window = self.uia.foreground_window()
        if window is not None:
            return window
        if self.adapter is not None and self.adapter.window is not None:
            return self.adapter.window
        raise WindowNotFound("No active window is available.")

    def window_box(self) -> List[int]:
        box = self.uia.box(self.active_window())
        if not box_valid(box):
            raise WindowNotFound("The active window has no visible area.")
        return box

    def foreground_title(self) -> str:
        window = self.uia.foreground_window()
        return self.uia.text(window, "Name") if window is not None else ""

    def roots_for(self, scope: str = "auto") -> List[Any]:
        """Which parts of the UI tree a query searches. auto = foreground window, then the app window."""
        scope = (scope or "auto").casefold()
        if scope == "taskbar":
            return self.uia.taskbar_roots()
        if scope == "desktop":
            return self.uia.top_windows()
        roots: List[Any] = []
        if scope in ("auto", "foreground"):
            foreground = self.uia.foreground_window()
            if foreground is not None:
                roots.append(foreground)
        if scope in ("auto", "window") and self.adapter is not None:
            window = self.adapter.window
            if window is not None and not any(self.uia.same(window, root) for root in roots):
                roots.append(window)
        return roots

    # ------------------------------------------------------------ observation
    def observe_ui(self, light: Optional[bool] = None) -> Dict[str, Any]:
        mode = self._observe_override or self.config.observe
        light = (mode == "light") if light is None else light
        try:
            window = self.active_window()
        except Exception as exc:
            return {"error": "no_active_window", "detail": str(exc)[:160]}
        try:
            cfg = self.config
            return self.uia.snapshot(
                window, max_nodes=cfg.snapshot_max_nodes, max_depth=cfg.snapshot_max_depth,
                budget_s=cfg.snapshot_budget_s, probe_limit=cfg.state_probe_limit, light=light,
            )
        except Exception as exc:
            return {"error": "ui_observation_failed", "detail": str(exc)[:160]}

    def observe_document(self) -> Dict[str, Any]:
        try:
            return self.adapter.observe_document(self)
        except Exception as exc:
            return {"error": "document_observation_failed", "detail": str(exc)[:180]}

    def observe(self) -> Dict[str, Any]:
        mode = self._observe_override or self.config.observe
        if mode == "none":
            return {"ui": None, "document": None}
        return {"ui": self.observe_ui(), "document": self.observe_document() if mode == "full" else None}

    # ------------------------------------------------------------- templating
    def _render(self, value: Any) -> Any:
        context = {"values": self.task_values, "task_id": self.task_id}

        def lookup(path: str) -> Any:
            current: Any = context
            for part in path.split("."):
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    raise TaskValidationError(f"Unknown template variable {{{{{path}}}}}")
            return current

        if isinstance(value, str):
            whole = _TEMPLATE.fullmatch(value.strip())
            if whole:
                return lookup(whole.group(1))
            return _TEMPLATE.sub(lambda m: str(lookup(m.group(1))), value)
        if isinstance(value, list):
            return [self._render(item) for item in value]
        if isinstance(value, dict):
            return {key: self._render(item) for key, item in value.items()}
        return value

    # ------------------------------------------------------------- step engine
    def _perform(
        self,
        action: Dict[str, Any],
        operation: Callable[[], None],
        *,
        wait: Optional[float] = None,
        interaction: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Run one UI operation and record before/after screenshots, observations, input events."""
        self._check_stop()
        rec, cfg = self.recorder, self.config
        if not rec.active:
            raise AutomationError("Start a task before performing UI actions.")
        details = interaction if interaction is not None else {}
        self.step_number += 1
        step = self.step_number
        ext = cfg.image_format
        take_shots = bool(getattr(cfg, "capture_screenshots", False))
        before_name = f"{step:04d}_before.{ext}" if take_shots else None
        after_name = f"{step:04d}_after.{ext}" if take_shots else None

        mouse_before = self.input.position()
        shape_before = winapi.cursor_shape()
        if take_shots:
            raw_before = rec.capture()
            rec.save(raw_before, before_name, mouse_before, shape_before)
            rec.set_baseline(raw_before)
        before = self.observe()
        self.input.reset_logs()
        started = datetime.now(timezone.utc)
        started_perf = time.perf_counter()
        ok, error, failure = True, None, None
        try:
            operation()
            self.sleep(cfg.post_action_wait if wait is None else wait)
        except Exception as exc:
            ok, failure = False, exc
            error = f"{type(exc).__name__}: {str(exc)[:240]}"
        ended_perf = time.perf_counter()
        ended = datetime.now(timezone.utc)
        after = self.observe()
        mouse_after = self.input.position()
        shape_after = winapi.cursor_shape()
        annotated = None
        if take_shots:
            raw_after = rec.capture()
            rec.save(raw_after, after_name, mouse_after, shape_after)
            if cfg.annotate:
                annotated = rec.save_annotated(
                    raw_after, f"{step:04d}_annotated.{ext}", pointer_xy=mouse_after, shape=shape_after,
                    target_box=details.get("target_box"), path=self.input.last_move_path,
                    click_xy=details.get("action_xy"), label=action.get("label"),
                )

        candidates = details.get("candidates") or action.get("candidates")
        selected = details.get("selected") or action.get("selected")
        tool = details.get("tool") or action.get("tool")
        value = details.get("value") or action.get("value")
        margin = details.get("margin") or action.get("margin")
        geometry = details.get("geometry") or action.get("geometry")
        is_editable = details.get("is_editable")
        if is_editable is None:
            is_editable = action.get("is_editable")
        if is_editable is None and tool and "type" in str(action.get("type", "")).casefold():
            is_editable = True

        record = {
            "goal": self.goal,
            "task_id": self.task_id,
            "values": self.task_values,
            "step": step,
            "started_utc": started.isoformat(),
            "ended_utc": ended.isoformat(),
            "started_epoch": started.timestamp(),
            "ended_epoch": ended.timestamp(),
            "duration_ms": round((ended_perf - started_perf) * 1000, 2),
            "screenshot": before_name,
            "observation": before,
            "action": action,
            "pointer": {
                "before_xy": mouse_before,
                "action_xy": details.get("action_xy"),
                "target_box": details.get("target_box"),
                "movement_path": self.input.last_move_path,
                "events": self.input.last_pointer_events,
                "after_xy": mouse_after,
            },
            "candidates": candidates,
            "selected": selected,
            "tool": tool,
            "value": value,
            "margin": margin,
            "geometry": geometry,
            "is_editable": bool(is_editable) if is_editable is not None else False,
            "input_events": self.input.last_input_events,
            "next_screenshot": after_name,
            "next_observation": after,
            "changed": before != after,
            "ok": ok,
            "error": error,
            # additions (old readers can ignore them)
            "app": self.adapter.name if self.adapter else None,
            "cursor": {"before": shape_before, "after": shape_after},
            "strategy": details.get("strategy"),
            "matched": details.get("matched"),
            "fallback": bool(details.get("fallback", False)),
            "human_like": bool(details.get("human_like", True)),
            "annotated_screenshot": annotated,
            "error_type": type(failure).__name__ if failure is not None else None,
        }
        rec.append(record)
        if failure is not None:
            self.log.error("step %d failed: %s", step, error)
            raise failure
        self.log.info("step %d ok: %s", step, action.get("label") or action.get("type"))

    # ---------------------------------------------------------------- primitives
    def click(
        self,
        target: Any,
        *,
        anchor: Any = "center",
        button: str = "left",
        count: int = 1,
        label: Optional[str] = None,
        candidates: Optional[List[Dict[str, Any]]] = None,
        selected: Optional[Dict[str, Any]] = None,
        tool: Optional[str] = None,
        value: Any = None,
        is_editable: bool = False,
        expect: Any = None,
        expect_timeout: Optional[float] = None,
        scroll_to_find: bool = False,
        scroll_target: Any = None,
        fallback_point: Any = None,
        timeout: Optional[float] = None,
        wait: Optional[float] = None,
    ) -> None:
        if scroll_to_find and not is_point_query(target):
            self.scroll_until_visible(target, scroll_target=scroll_target)
        details: Dict[str, Any] = {}
        if candidates is not None:
            details["candidates"] = candidates
        if selected is not None:
            details["selected"] = selected
        if tool is not None:
            details["tool"] = tool
        if value is not None:
            details["value"] = value
        if is_editable:
            details["is_editable"] = True

        def operation() -> None:
            point: List[int]
            box: Any
            match = None
            try:
                if is_point_query(target):
                    point, box = self.locator.point_for(target)
                else:
                    match = self.locator.resolve(target, timeout=timeout)
                    point, box = match.point(anchor), match.box
            except TargetNotFound:
                if fallback_point is None:
                    raise
                rel = fallback_point if isinstance(fallback_point, (list, tuple)) else fallback_point.get("window_point")
                box = self.window_box()
                point = denormalize(rel, box)
                details.update(fallback=True, strategy="window_point_fallback")
                self.log.warning("target not found; clicking the fallback point %s", point)
            if isinstance(target, dict) and "placeholder" in target:
                details.setdefault("is_editable", True)
            if match is not None:
                details.update(strategy=match.strategy, matched=match.info())
            details.update(action_xy=point, target_box=box)
            self.input.click(point[0], point[1], button=button, count=count)
            if expect:
                self.conditions.wait(expect, expect_timeout, label=label or "Expectation after click")

        self._perform(
            {
                "type": "click" if count == 1 else "double_click",
                "target": target,
                "anchor": anchor,
                "button": button,
                "label": label,
                "tool": tool,
                "value": value,
                "candidates": candidates,
                "selected": selected,
                "is_editable": is_editable,
            },
            operation,
            wait=wait,
            interaction=details,
        )

    def hover(self, target: Any, *, label: Optional[str] = None) -> None:
        details: Dict[str, Any] = {}

        def operation() -> None:
            point, box = self.locator.point_for(target)
            details.update(action_xy=point, target_box=box)
            self.input.move_to(*point)

        self._perform({"type": "move_mouse", "target": target, "label": label}, operation, interaction=details)

    def drag(
        self,
        start: Any,
        end: Any,
        *,
        label: Optional[str] = None,
        margin: Optional[Dict[str, Any]] = None,
        geometry: Optional[Dict[str, Any]] = None,
    ) -> None:
        details: Dict[str, Any] = {}
        if margin is not None:
            details["margin"] = margin
        if geometry is not None:
            details["geometry"] = geometry

        def operation() -> None:
            start_point, start_box = self.locator.point_for(start)
            end_point, end_box = self.locator.point_for(end)
            details.update(action_xy=end_point, target_box={"start": start_box, "end": end_box})
            self.input.drag(start_point, end_point, duration=0.45)

        action: Dict[str, Any] = {"type": "drag", "start": start, "end": end, "label": label}
        if margin:
            action["margin"] = margin
        if geometry:
            action["geometry"] = geometry
        self._perform(action, operation, interaction=details)

    def scroll(
        self,
        amount: int = -3,
        *,
        target: Any = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
        label: Optional[str] = None,
    ) -> None:
        details: Dict[str, Any] = {}
        if target is None and x is None:
            target = {"window_point": [0.6, 0.55]}

        def operation() -> None:
            if target is not None:
                point, box = self.locator.point_for(target)
            else:
                point, box = [int(x), int(y)], None  # type: ignore[arg-type]
            details.update(action_xy=point, target_box=box)
            self.input.scroll(int(amount), point[0], point[1])

        self._perform(
            {"type": "scroll", "target": target, "amount": amount, "label": label}, operation, interaction=details
        )

    def type_text(self, value: str, tool: str = "tool_text_generation", *, is_editable: bool = True,
                  replace_existing: bool = True, label: Optional[str] = None,
                  wait: Optional[float] = None) -> None:
        text = str(value)

        def operation() -> None:
            if is_editable and replace_existing:
                # The focused field/document is replaced instead of silently appending to a draft.
                self.input.press("ctrl+a")
                self.input.press("backspace")
            self.input.type_text(text)

        self._perform(
            {"type": "type", "tool": tool, "value": text, "is_editable": is_editable,
             "replace_existing": replace_existing, "label": label},
            operation,
            wait=0.2 if wait is None else wait,
            interaction={"tool": tool, "value": text, "is_editable": is_editable,
                         "replace_existing": replace_existing},
        )

    def press_key(self, key: str, *, label: Optional[str] = None, wait: Optional[float] = None) -> None:
        self.input.check_key(key)
        self._perform(
            {"type": "key", "key": key, "label": label},
            lambda: self.input.press(key),
            wait=0.1 if wait is None else wait,
        )

    def wait_seconds(self, seconds: float, label: str = "Wait") -> None:
        self._perform(
            {"type": "wait", "seconds": seconds, "label": label},
            lambda: self.sleep(seconds),
            wait=0,
        )

    def wait_for(self, cond: Any, timeout: Optional[float] = None, *, label: str = "Wait for the screen",
                 soft: bool = False) -> None:
        """Recorded wait: polls until ``cond`` holds (no input is sent)."""
        self._perform(
            {"type": "wait_for", "condition": cond, "timeout": timeout, "label": label},
            lambda: self.conditions.wait(cond, timeout, label=label, soft=soft),
            wait=0,
        )

    def poll(self, cond: Any, timeout: Optional[float] = None, *, soft: bool = True, label: str = "") -> bool:
        """Unrecorded check used inside macros."""
        return self.conditions.wait(cond, timeout, label=label, soft=soft)

    def has_target(self, query: Any) -> bool:
        if is_point_query(query):
            return True
        return self.locator.find_once(query) is not None

    def wait_for_target(self, query: Any, timeout: Optional[float] = None) -> Optional[Any]:
        return self.locator.wait_for(query, self.config.resolve_timeout if timeout is None else timeout)

    def scroll_until_visible(self, target: Any, *, scroll_target: Any = None) -> bool:
        """Recorded wheel scrolling (down, then back up past the start) until ``target`` is on screen."""
        if self.locator.find_once(target) is not None:
            return True
        cfg = self.config
        name = Query.parse(target).describe()
        for amount, steps in ((cfg.scroll_scan_amount, cfg.scroll_scan_steps), (-cfg.scroll_scan_amount, cfg.scroll_scan_steps * 2)):
            for _ in range(steps):
                self.scroll(amount, target=scroll_target, label=f"Scroll to look for {name}")
                if self.locator.find_once(target) is not None:
                    return True
        return False

    # ----------------------------------------------------------------- galleries
    @staticmethod
    def _tile_matches(tile: Dict[str, Any], names: Sequence[str], patterns: Sequence[Any]) -> bool:
        lowered = str(tile["name"]).casefold()
        return any(name in lowered for name in names) or any(p.search(str(tile["name"])) for p in patterns)

    def _collect_tiles(self, container: Any, names: Sequence[str], patterns: Sequence[Any],
                       roles: Sequence[str], min_size: Sequence[int]) -> List[Dict[str, Any]]:
        size = (int(min_size[0]), int(min_size[1]))
        if container is not None:
            match = self.locator.find_once(container, require_visible=False)
            if match is None:
                return []
            return self.locator.tiles_in(match.control, roles=roles, min_size=size, clip=match.box)
        tiles = self.locator.tiles_in(self.active_window(), roles=roles, min_size=size)
        groups = self.locator.tile_groups(tiles)
        if not groups:
            return []
        if names or patterns:
            for group in groups:
                if any(self._tile_matches(tile, names, patterns) for tile in group):
                    return group
        return groups[0]

    def _choose_tile(self, tiles: List[Dict[str, Any]], names: Sequence[str], patterns: Sequence[Any],
                     index: Optional[int], avoid_selected: bool, fallback: str) -> int:
        if names or patterns:
            matched = [i for i, tile in enumerate(tiles) if self._tile_matches(tile, names, patterns)]
            matched.sort(key=lambda i: (str(tiles[i]["name"]).strip().casefold() not in names, len(str(tiles[i]["name"]))))
            for i in matched:
                if not (avoid_selected and tiles[i]["selected"] is True):
                    return i
        elif index is not None:
            return min(max(0, int(index)), len(tiles) - 1)
        if fallback == "first_unselected":
            for i, tile in enumerate(tiles):
                if tile["selected"] is not True:
                    return i
            return 0
        if fallback == "first":
            return 0
        raise TargetNotFound(
            f"No gallery tile matched names={list(names)} among {[t['name'] for t in tiles]}",
            hint="Run with --dump-ui to see the real tile names, or allow fallback='first_unselected'.",
        )

    def pick_tile(
        self,
        *,
        container: Any = None,
        names: Optional[Sequence[str]] = None,
        regex: Optional[Sequence[str]] = None,
        index: Optional[int] = None,
        avoid_selected: bool = False,
        fallback: str = "first_unselected",
        roles: Sequence[str] = ("button", "listitem"),
        min_size: Sequence[int] = (90, 64),
        tool: str = "tool_template_selection",
        label: Optional[str] = None,
        expect_selected: bool = True,
        timeout: Optional[float] = None,
        wait: float = 0.7,
        theme_value: str = "",
    ) -> None:
        """Click one tile of a gallery (themes, templates, layouts...). Records every candidate tile."""
        wanted = [str(n).strip().casefold() for n in (names or []) if str(n).strip()]
        patterns = [re.compile(str(r), re.IGNORECASE) for r in (regex or [])]
        details: Dict[str, Any] = {}

        def operation() -> None:
            limit = self.config.resolve_timeout if timeout is None else timeout
            end = time.monotonic() + max(0.0, limit)
            tiles: List[Dict[str, Any]] = []
            while True:
                tiles = self._collect_tiles(container, wanted, patterns, roles, min_size)
                if tiles or time.monotonic() >= end:
                    break
                time.sleep(self.config.poll_interval)
            if not tiles:
                raise TargetNotFound(
                    "No gallery tiles are visible.",
                    hint="Open the page that shows the gallery first, or pass a 'container' target.",
                )
            tiles = [tiles[i] for i in reading_order([tile["box"] for tile in tiles])]
            chosen_index = self._choose_tile(tiles, wanted, patterns, index, avoid_selected, fallback)
            chosen = tiles[chosen_index]
            chosen_name = str(chosen["name"]) or theme_value or f"Tile {chosen_index + 1}"
            point = box_center(chosen["box"])
            details.update(
                action_xy=point, target_box=chosen["box"], tool=tool, value=theme_value or chosen_name,
                strategy="gallery_tile",
                candidates=[
                    {"index": i, "name": str(t["name"]) or f"Tile {i + 1}", "selected": t["selected"],
                     "box": t["box"], "point": box_center(t["box"])}
                    for i, t in enumerate(tiles)
                ],
                selected={"index": chosen_index, "name": chosen_name, "point": point, "box": chosen["box"]},
            )
            self.input.click(point[0], point[1])
            if expect_selected and chosen["selected"] is not None:
                self._confirm_tile_selected(container, roles, min_size, chosen_name, point)

        self._perform(
            {
                "type": "click",
                "target": {"gallery": container if container is not None else "auto", "names": list(names or []),
                           "index": index},
                "label": label or "Choose a tile from the gallery",
                "tool": tool,
                "value": theme_value or None,
            },
            operation,
            wait=wait,
            interaction=details,
        )

    def _tile_state(self, container: Any, name: str, roles: Sequence[str], min_size: Sequence[int]) -> Optional[bool]:
        tiles = self._collect_tiles(container, [name.casefold()], [], roles, min_size)
        for tile in tiles:
            if str(tile["name"]).strip().casefold() == name.strip().casefold():
                return tile["selected"]
        return None

    def _confirm_tile_selected(self, container: Any, roles: Sequence[str], min_size: Sequence[int],
                               name: str, point: Sequence[int]) -> None:
        for attempt in (1, 2):
            end = time.monotonic() + self.config.resolve_timeout
            seen_false = False
            while time.monotonic() < end:
                state = self._tile_state(container, name, roles, min_size)
                if state is True:
                    return
                if state is None:  # tile went stale or the pattern is unreadable: cannot verify, do not fail
                    self.log.warning("could not read the selection state of %r; assuming the click worked", name)
                    return
                seen_false = True
                time.sleep(self.config.poll_interval)
            if attempt == 1 and seen_false:
                self.log.warning("tile %r is not selected yet; clicking it once more", name)
                self.input.click(point[0], point[1])
        raise VerificationFailed(f"The tile {name!r} did not become selected.")

    # ------------------------------------------------------------------ launching
    def launch_process(self, *, command: Optional[Sequence[str]] = None, uri: Optional[str] = None,
                       label: Optional[str] = None) -> None:
        """NON-human fallback: start a program or URI directly. Blocked unless the policy allows it,
        and flagged ``human_like: false`` in the trajectory so it can be filtered out of a dataset."""
        if not self.policy.allow_nonhuman_fallbacks:
            raise PolicyViolation(
                "Direct process/URI launching is a non-human shortcut and is disabled.",
                hint="Pass --allow-fallback-launch (or Policy(allow_nonhuman_fallbacks=True)) to permit it.",
            )
        if not (command or uri):
            raise TaskValidationError("launch_process needs a command or a uri.")

        def operation() -> None:
            if uri:
                if os.name != "nt":
                    raise PlatformError("URI launching needs Windows.")
                os.startfile(uri)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(list(command or []), close_fds=True)

        self._perform(
            {"type": "launch_process", "command": list(command) if command else None, "uri": uri,
             "label": label or "Launch directly (fallback)"},
            operation,
            wait=1.0,
            interaction={"fallback": True, "human_like": False, "strategy": "direct_launch"},
        )

    def open_app(self, adapter: Any, *, strategies: Optional[Sequence[str]] = None,
                 timeout: Optional[float] = None) -> None:
        """Bring ``adapter``'s window up: reuse it if open, else Start-menu search, else (if allowed) direct launch."""
        limit = self.config.wait_timeout if timeout is None else timeout
        deadline = time.monotonic() + max(0.0, float(limit))
        existing = adapter.find_window(self)
        if existing is not None:
            adapter.window = existing
            if not adapter.is_foreground(self):
                adapter.focus(self, record=True)
            return
        problems: List[str] = []
        for strategy in strategies or ["start_menu", "direct"]:
            remaining = max(0.0, deadline - time.monotonic())
            if remaining <= 0:
                problems.append(f"{strategy}: blocked (shared open timeout expired)")
                break
            try:
                if strategy == "start_menu":
                    self._open_via_start_menu(adapter, deadline=deadline)
                elif strategy == "direct":
                    self.launch_process(command=adapter.launch_command, uri=adapter.launch_uri,
                                        label=f"Launch {adapter.display_name} directly (fallback)")
                else:
                    raise TaskValidationError(f"Unknown open strategy {strategy!r}")
                adapter.window = adapter.wait_for_window(self, remaining)
                adapter.focus(self, record=False)
                return
            except PolicyViolation as exc:
                problems.append(f"{strategy}: blocked ({exc})")
            except (AutomationError, ValueError) as exc:
                problems.append(f"{strategy}: {exc}")
        raise WindowNotFound(
            f"Could not open {adapter.display_name}: " + " | ".join(problems),
            hint="Check the Start button / search names with --dump-ui, or allow --allow-fallback-launch.",
        )

    def _open_via_start_menu(self, adapter: Any, *, deadline: Optional[float] = None) -> None:
        term = adapter.search_term or adapter.display_name or adapter.name
        remaining = lambda: max(0.0, deadline - time.monotonic()) if deadline is not None else self.config.wait_timeout
        if self.foreground_title().strip().casefold() not in ("start", "search", "windows search"):
            self.click(
                {"any_of": self.labels("start"), "automation_id": "StartButton", "role": "button", "scope": "taskbar"},
                label="Open the Start menu",
            )
        box_query = {"any_of": self.labels("start_search"), "role": "edit", "scope": "foreground"}
        if self.wait_for_target(box_query, timeout=min(2.0, remaining())) is not None:
            self.click(box_query, label="Focus the Start search box")
        self.type_text(term, tool="tool_app_search", label=f"Search for {term}")
        result = {"any_of": list(adapter.result_names or (term,)), "exclude_role": ["edit"], "scope": "foreground"}
        if self.wait_for_target(result, timeout=min(self.config.app_search_timeout, remaining())) is None:
            # The search box is still focused, so Enter asks Windows to open its best result.
            self.press_key("enter", label=f"Keyboard fallback: open the {adapter.display_name} search result")
            return

        self.wait_seconds(
            min(self.config.app_result_settle_seconds, remaining()),
            label=f"Wait for the {adapter.display_name} search result to settle",
        )
        try:
            self.click(result, label=f"Click the {adapter.display_name} search result")
        except TargetNotFound:
            # The result may have appeared and then shifted while the menu animated.
            self.wait_seconds(0.3, label="Wait for the app search result to settle again")
            if self.foreground_title().strip().casefold() in ("start", "search", "windows search"):
                self.press_key("enter", label=f"Keyboard fallback: open {adapter.display_name}")
                return
            raise

        try:
            adapter.window = adapter.wait_for_window(self, min(self.config.app_activation_timeout, remaining()))
            return
        except WindowNotFound:
            # Some Start results first select the row. Double-click only while that exact
            # result remains visible; otherwise let open_app's bounded window wait continue.
            if self.wait_for_target(result, timeout=0.5) is not None:
                self.wait_seconds(0.3, label=f"Wait before double-clicking {adapter.display_name}")
                try:
                    self.click(result, count=2, label=f"Double-click the {adapter.display_name} search result")
                    return
                except TargetNotFound:
                    if self.foreground_title().strip().casefold() in ("start", "search", "windows search"):
                        self.press_key("enter", label=f"Keyboard fallback: open {adapter.display_name}")
                        return
                    raise

    # -------------------------------------------------------------------- running
    def connect(self) -> None:
        """Attach to the current app's window (adapters decide whether to launch it)."""
        self.adapter.connect(self)

    def execute_action(self, action: Dict[str, Any]) -> None:
        """Execute one action dict from a task file (templates, guards and recovery included)."""
        action = self._render(action)
        if not isinstance(action, dict):
            raise TaskValidationError("An action must be an object.")
        spec = get_action(action.get("type", ""))
        guard = action.get("when")
        if guard is not None and not self.conditions.holds(guard):
            self.log.info("skip %s: its 'when' condition is not met", spec.name)
            return
        previous = self._observe_override
        if action.get("observe"):
            self._observe_override = str(action["observe"])
        try:
            spec.handler(self, action)
        except Exception as exc:
            if is_fatal(exc) or not self._recover(action, exc):
                raise
        finally:
            self._observe_override = previous

    def _recover(self, action: Dict[str, Any], exc: Exception) -> bool:
        on_fail = action.get("on_fail")
        if isinstance(on_fail, list):
            self.log.warning("%s failed (%s); running its on_fail actions", action.get("type"), exc)
            self.recovered_failures.append({
                "action": action.get("type"),
                "label": action.get("label"),
                "error": f"{type(exc).__name__}: {exc}",
                "recovery": "on_fail",
            })
            for fallback in on_fail:
                self.execute_action(fallback)
            return True
        if action.get("optional") or on_fail in ("continue", "skip") or self.config.continue_on_error:
            self.log.warning("%s failed but the run continues: %s", action.get("type"), exc)
            self.recovered_failures.append({
                "action": action.get("type"),
                "label": action.get("label"),
                "error": f"{type(exc).__name__}: {exc}",
                "recovery": "continue",
            })
            return True
        return False

    def run_actions(self, actions: Sequence[Dict[str, Any]]) -> None:
        for action in actions:
            self._check_stop()
            self.execute_action(action)

    def start_task(self, task: Dict[str, Any], *, values: Optional[Dict[str, Any]] = None) -> Path:
        """Initialize a recorded task without executing its actions.

        This lets a persistent JSON host execute an action chunk, inspect the UI, and
        continue the same recorded run in a later request.
        """
        if self.recorder.active:
            raise AutomationError("A task is already active on this runner.")
        self.clear_stop()
        task = copy.deepcopy(task)
        if values:
            task.setdefault("values", {}).update(values)
        for warning in validate_task(task):
            self.log.warning(warning)
        self.task_id = str(task["task_id"])
        self.goal = str(task["goal"])
        self.task_values = dict(task.get("values", {}))
        self.step_number = 0
        self.recovered_failures = []
        self.recorder.run_dir = None
        self.recorder.trajectory_path = None
        self.use_app(task.get("app") or self.default_app)
        try:
            self.connect()
            self.recorder.begin()
            self.log.info("task %s started in %s", self.task_id, self.recorder.run_dir)
            assert self.recorder.run_dir is not None
            return self.recorder.run_dir
        except KeyboardInterrupt:
            if self.recorder.run_dir is not None:
                self.finish_task("aborted")
            else:
                self.recorder.close()
            raise
        except StopRequested:
            if self.recorder.run_dir is not None:
                self.finish_task("aborted", reason="operator_stop")
            else:
                self.recorder.close()
            raise
        except Exception as exc:
            if self.recorder.run_dir is not None:
                self.finish_task("failed", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-4000:])
            else:
                self.recorder.close()
            raise

    def finish_task(self, status: str = "complete", **extra: Any) -> Path:
        """Finish the active run and return its trace directory."""
        run_dir = self.recorder.run_dir
        if run_dir is None:
            raise AutomationError("There is no active task run to finish.")
        try:
            self.recorder.finish(status, **extra)
            if status == "complete":
                self.log.info("task %s complete: %d steps", self.task_id, self.step_number)
        finally:
            self.recorder.close()
        return run_dir

    def run(self, task: Dict[str, Any], *, values: Optional[Dict[str, Any]] = None) -> Path:
        """Run one complete task and return the folder that holds its dataset."""
        task = copy.deepcopy(task)
        if values:
            task.setdefault("values", {}).update(values)
        self.start_task(task)
        try:
            self.run_actions(task["actions"])
            status = "partial" if self.recovered_failures else "complete"
            extra = {"recovered_failures": self.recovered_failures} if self.recovered_failures else {}
            return self.finish_task(status, **extra)
        except KeyboardInterrupt:
            self.finish_task("aborted")
            raise
        except StopRequested as exc:
            self.finish_task("aborted", reason="operator_stop", error=str(exc))
            raise
        except Exception as exc:
            self.finish_task("failed", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-4000:])
            raise

    def run_variants(self, task: Dict[str, Any], variants: Optional[Sequence[Dict[str, Any]]] = None,
                     *, repeat: int = 1) -> List[Path]:
        """Run a task once per value set in ``variants`` (default: task['variants']), ``repeat`` times each.
        This is how one task file turns into many dataset runs."""
        sets = list(variants if variants is not None else task.get("variants") or [{}])
        runs: List[Path] = []
        total = len(sets) * max(1, repeat)
        counter = 0
        for override in sets:
            for _ in range(max(1, repeat)):
                counter += 1
                self.log.info("run %d/%d with values %s", counter, total, override or "{}")
                try:
                    runs.append(self.run(task, values=override))
                except Exception:
                    if not self.config.continue_on_error:
                        raise
        return runs

    def dump_ui(self, app: Optional[str] = None, *, delay: float = 0.0, max_depth: int = 8, max_nodes: int = 800) -> List[str]:
        """Text tree of an app's window (or the foreground window): shows the real names on this PC."""
        window = None
        if app:
            adapter = self.use_app(app)
            window = adapter.find_window(self)
        if delay:
            time.sleep(delay)
        if window is None:
            window = self.active_window()
        return self.uia.dump_tree(window, max_depth=max_depth, max_nodes=max_nodes)
