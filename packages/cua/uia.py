"""UI Automation access layer.

Everything that touches the ``uiautomation`` package lives here so the rest of the framework works
with plain Python values (names, boxes, dicts) and can be tested against a fake desktop.
Every COM call is wrapped: a stale or protected element is skipped, never a crash.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional, Tuple

from . import winapi
from .errors import DependencyError
from .geometry import box_from_rect


@dataclass
class WindowSpec:
    """How to recognise one app's top-level window. All given fields must match."""

    class_names: Tuple[str, ...] = ()
    title_regex: str = ""
    titles: Tuple[str, ...] = ()
    process_names: Tuple[str, ...] = ()

    @classmethod
    def from_any(cls, data: Any) -> "WindowSpec":
        if isinstance(data, WindowSpec):
            return data
        data = dict(data or {})
        return cls(
            class_names=tuple(data.get("class_names", ()) or ()),
            title_regex=str(data.get("title_regex", "") or ""),
            titles=tuple(data.get("titles", ()) or ()),
            process_names=tuple(data.get("process_names", ()) or ()),
        )

    def is_empty(self) -> bool:
        return not (self.class_names or self.title_regex or self.titles or self.process_names)

    def matches(self, *, class_name: str, title: str, process: str = "") -> bool:
        if self.is_empty():
            return False
        if self.class_names and class_name.casefold() not in {c.casefold() for c in self.class_names}:
            return False
        if self.titles and title.casefold() not in {t.casefold() for t in self.titles}:
            return False
        if self.title_regex and not re.search(self.title_regex, title, re.IGNORECASE):
            return False
        if self.process_names and process.casefold() not in {p.casefold() for p in self.process_names}:
            return False
        return True


_SELECTION_TYPES = ("listitem", "tabitem", "radiobutton", "treeitem", "dataitem", "menuitem")
_TOGGLE_TYPES = ("checkbox", "button", "splitbutton", "menuitem")


class UIA:
    def __init__(self, auto_module: Any = None):
        if auto_module is None:
            try:
                import uiautomation as auto_module  # type: ignore[no-redef]
            except ImportError as exc:
                raise DependencyError("Install uiautomation with: pip install uiautomation") from exc
        self.auto = auto_module

    # ------------------------------------------------------------ primitives
    def root(self) -> Any:
        return self.auto.GetRootControl()

    @staticmethod
    def text(control: Any, attribute: str, default: str = "") -> str:
        try:
            value = str(getattr(control, attribute) or default)
        except Exception:
            value = str(default)
        # Some Windows UIA providers return lone UTF-16 surrogates in control names.
        # Normalize valid pairs and replace unpaired code units before they reach JSON/logs.
        return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")

    def box(self, control: Any) -> List[int]:
        try:
            return box_from_rect(control.BoundingRectangle)
        except Exception:
            return [0, 0, 0, 0]

    def children(self, control: Any) -> List[Any]:
        try:
            return list(control.GetChildren())
        except Exception:
            return []

    def walk(
        self,
        root: Any,
        max_nodes: int = 450,
        max_depth: int = 9,
        deadline: Optional[float] = None,
    ) -> Iterator[Tuple[Any, int]]:
        """Depth-first, document-order walk yielding (control, depth). Bounded by nodes, depth and time."""
        if max_depth < 1:
            return
        stack = [(child, 1) for child in reversed(self.children(root))]
        count = 0
        while stack and count < max_nodes:
            if deadline is not None and time.monotonic() > deadline:
                return
            control, depth = stack.pop()
            count += 1
            yield control, depth
            if depth < max_depth:
                for child in reversed(self.children(control)):
                    stack.append((child, depth + 1))

    @staticmethod
    def same(a: Any, b: Any) -> bool:
        if a is b:
            return True
        try:
            handle_a, handle_b = int(a.NativeWindowHandle), int(b.NativeWindowHandle)
            return handle_a != 0 and handle_a == handle_b
        except Exception:
            return False

    # --------------------------------------------------------------- windows
    def foreground_window(self) -> Optional[Any]:
        try:
            control = self.auto.GetForegroundControl()
        except Exception:
            return None
        while control is not None:
            if "window" in self.text(control, "ControlTypeName").casefold():
                return control
            try:
                control = control.GetParentControl()
            except Exception:
                return None
        return None

    def focused(self) -> Optional[Any]:
        try:
            return self.auto.GetFocusedControl()
        except Exception:
            return None

    def top_windows(self) -> List[Any]:
        # Enumerating Desktop.GetChildren() can block while UIA walks every open
        # window/provider. Enumerate HWNDs first, then create controls only for
        # the matching app windows.
        if not winapi.IS_WINDOWS:
            return self.children(self.root())
        controls: List[Any] = []
        for hwnd, _class_name, _title, _pid in winapi.top_level_windows():
            try:
                control = self.auto.ControlFromHandle(hwnd)
                if control is not None:
                    controls.append(control)
            except Exception:
                continue
        return controls

    def window_matches(self, window: Any, spec: WindowSpec) -> bool:
        process = ""
        if spec.process_names:
            try:
                process = winapi.process_image_name(int(window.ProcessId))
            except Exception:
                process = ""
        return spec.matches(
            class_name=self.text(window, "ClassName"),
            title=self.text(window, "Name"),
            process=process,
        )

    def find_windows(self, spec: WindowSpec) -> List[Any]:
        if spec.is_empty():
            return []
        if not winapi.IS_WINDOWS:
            return [window for window in self.top_windows() if self.window_matches(window, spec)]
        matches: List[Any] = []
        for hwnd, class_name, title, pid in winapi.top_level_windows():
            process = winapi.process_image_name(pid) if spec.process_names else ""
            if not spec.matches(class_name=class_name, title=title, process=process):
                continue
            try:
                control = self.auto.ControlFromHandle(hwnd)
                if control is not None:
                    matches.append(control)
            except Exception:
                continue
        return matches

    def taskbar_roots(self) -> List[Any]:
        names = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")
        return [w for w in self.top_windows() if self.text(w, "ClassName") in names]

    def window_state(self, control: Any) -> Optional[str]:
        try:
            pattern = control.GetWindowPattern()
            if pattern is None:
                return None
            return {0: "normal", 1: "maximized", 2: "minimized"}.get(int(pattern.WindowVisualState))
        except Exception:
            return None

    # -------------------------------------------------------------- patterns
    def is_offscreen(self, control: Any) -> bool:
        try:
            return bool(control.IsOffscreen)
        except Exception:
            return False

    def selected(self, control: Any) -> Optional[bool]:
        try:
            pattern = control.GetSelectionItemPattern()
            return None if pattern is None else bool(pattern.IsSelected)
        except Exception:
            return None

    def toggle_state(self, control: Any) -> Optional[str]:
        try:
            pattern = control.GetTogglePattern()
            if pattern is None:
                return None
            return {0: "off", 1: "on", 2: "indeterminate"}.get(int(pattern.ToggleState))
        except Exception:
            return None

    def value(self, control: Any) -> Optional[str]:
        try:
            pattern = control.GetValuePattern()
            if pattern is None:
                return None
            value = str(pattern.Value)
            return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
        except Exception:
            return None

    def _states(self, control: Any, control_type: str) -> Dict[str, Any]:
        found: Dict[str, Any] = {}
        if any(key in control_type for key in _SELECTION_TYPES):
            state = self.selected(control)
            if state is not None:
                found["selected"] = state
        if any(key in control_type for key in _TOGGLE_TYPES):
            toggle = self.toggle_state(control)
            if toggle is not None:
                found["toggle"] = toggle
        return found

    # -------------------------------------------------------------- snapshots
    def snapshot(
        self,
        window: Any,
        *,
        max_nodes: int = 450,
        max_depth: int = 9,
        budget_s: float = 4.0,
        probe_limit: int = 80,
        light: bool = False,
    ) -> Dict[str, Any]:
        """Observation dict. Same keys as the original runner plus selected/toggle state on some items."""
        elements: List[Dict[str, Any]] = []
        editable: List[Dict[str, Any]] = []
        visited = 0
        timed_out = False
        if not light:
            deadline = time.monotonic() + budget_s
            probes = 0
            for control, _depth in self.walk(window, max_nodes=max_nodes, max_depth=max_depth, deadline=deadline):
                visited += 1
                try:
                    name = self.text(control, "Name")
                    automation_id = self.text(control, "AutomationId")
                    if not (name or automation_id):
                        continue
                    control_type = self.text(control, "ControlTypeName")
                    box = box_from_rect(control.BoundingRectangle)
                    enabled = bool(control.IsEnabled)
                except Exception:
                    continue
                lowered = control_type.casefold()
                item: Dict[str, Any] = {
                    "name": name,
                    "automation_id": automation_id,
                    "control_type": control_type,
                    "box": box,
                    "enabled": enabled,
                    "is_editable": enabled and any(key in lowered for key in ("edit", "document")),
                }
                if probes < probe_limit and any(key in lowered for key in _SELECTION_TYPES + _TOGGLE_TYPES):
                    probes += 1
                    item.update(self._states(control, lowered))
                elements.append(item)
                if item["is_editable"]:
                    editable.append(item)
            timed_out = time.monotonic() > deadline
        foreground = focused = None
        try:
            control = self.auto.GetForegroundControl()
            if control:
                foreground = {"name": self.text(control, "Name"), "class": self.text(control, "ClassName")}
        except Exception:
            pass
        try:
            control = self.auto.GetFocusedControl()
            if control:
                focused = {
                    "name": self.text(control, "Name"),
                    "automation_id": self.text(control, "AutomationId"),
                    "control_type": self.text(control, "ControlTypeName"),
                    "box": self.box(control),
                }
        except Exception:
            pass
        try:
            hwnd = int(getattr(window, "NativeWindowHandle", 0) or 0)
        except Exception:
            hwnd = 0
        return {
            "window": {
                "name": self.text(window, "Name"),
                "class": self.text(window, "ClassName"),
                "state": winapi.window_state(hwnd),
                "box": self.box(window),
            },
            "screen_size": winapi.screen_size(),
            "open_windows": winapi.open_windows_summary(),
            "foreground": foreground,
            "focused": focused,
            "elements": elements,
            "editable_elements": editable,
            "truncated": visited >= max_nodes or timed_out,
        }

    def dump_tree(self, root: Any, max_depth: int = 8, max_nodes: int = 800, seconds: float = 20.0) -> List[str]:
        """Human-readable tree, used by ``--dump-ui`` to discover real element names on your machine."""
        lines = []
        deadline = time.monotonic() + seconds
        for control, depth in self.walk(root, max_nodes=max_nodes, max_depth=max_depth, deadline=deadline):
            control_type = self.text(control, "ControlTypeName")
            lowered = control_type.casefold()
            extras = self._states(control, lowered)
            suffix = "".join(f" {key}={value}" for key, value in extras.items())
            lines.append(
                f"{'  ' * (depth - 1)}{control_type} name={self.text(control, 'Name')!r} "
                f"id={self.text(control, 'AutomationId')!r} class={self.text(control, 'ClassName')!r} "
                f"box={self.box(control)}{suffix}"
            )
        return lines
