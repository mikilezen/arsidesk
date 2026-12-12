"""Find things on screen.

A *target* is what a task file uses to say "this control". It can be:

* a string or list of strings:                    "Themes"  /  ["Themes", "Theme"]
* a name query:                                   {"any_of": [...], "role": "listitem", ...}
* absolute pixels:                                {"x": 640, "y": 360}  /  [640, 360]
* a point inside another element:                 {"relative_to": <query>, "relative_point": [0.5, 0.9]}
* a point inside the active window:               {"window_point": [0.5, 0.1]}
* app specific points (PowerPoint):               {"slide_point": [...]}  /  {"placeholder": "title"}

Name queries are *alternatives*: a control matches when any name / automation_id / regex matches;
``role``, ``exclude_role`` and ``class_name`` are filters. Ranking: exact name, regex, contains.
Fallbacks, in order: strict role -> relaxed role (role filter dropped) -> keep polling until the
timeout. ``scroll_to_find`` on an action adds recorded scroll steps for off-screen items.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .errors import TargetNotFound
from .geometry import anchor_point, box_intersects, box_size, box_valid, denormalize, in_region

POINT_KEYS = ("relative_to", "window_point", "slide_point", "placeholder")


def _as_list(value: Any) -> list[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def is_point_query(raw: Any) -> bool:
    """True when ``raw`` is a screen position rather than a name query."""
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        return all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in raw)
    if isinstance(raw, dict):
        return ("x" in raw and "y" in raw) or any(key in raw for key in POINT_KEYS)
    return False


@dataclass
class Query:
    names: list[str] = field(default_factory=list)
    automation_ids: list[str] = field(default_factory=list)
    regexes: list[Any] = field(default_factory=list)
    role: str = ""
    exclude_roles: list[str] = field(default_factory=list)
    class_names: list[str] = field(default_factory=list)
    index: int = 0
    scope: str = "auto"
    prefer_region: str = ""
    exact: bool = False
    enabled: bool = True
    allow_relaxed: bool = True
    min_size: tuple[int, int] | None = None
    within: Any = None
    raw: Any = None

    @classmethod
    def parse(cls, raw: Any) -> Query:
        if isinstance(raw, Query):
            return raw
        original = raw
        if isinstance(raw, str):
            raw = {"any_of": [raw]}
        elif isinstance(raw, (list, tuple)):
            raw = {"any_of": list(raw)}
        if not isinstance(raw, dict):
            raise TypeError("A target must be a UI name query or an x/y coordinate object.")
        if "x" in raw and "y" in raw:
            raise TypeError("Coordinates do not resolve to a UI element; use the click action directly.")

        names = raw.get("any_of") or raw.get("contains") or raw.get("name_contains") or raw.get("name")
        wanted = [str(n).strip().casefold() for n in _as_list(names) if str(n).strip()]
        automation_ids = [str(a).strip().casefold() for a in _as_list(raw.get("automation_id")) if str(a).strip()]
        try:
            regexes = [re.compile(str(r), re.IGNORECASE) for r in _as_list(raw.get("regex"))]
        except re.error as exc:
            raise ValueError(f"Bad regex in target query {raw}: {exc}") from exc
        role = str(raw.get("role", "") or "").casefold()
        class_names = [str(c).casefold() for c in _as_list(raw.get("class_name"))]
        if not (wanted or automation_ids or regexes or role or class_names):
            raise ValueError(f"Target query needs any_of, contains, or name: {raw}")
        prefer = raw.get("prefer") or {}
        min_size = raw.get("min_size")
        return cls(
            names=wanted,
            automation_ids=automation_ids,
            regexes=regexes,
            role=role,
            exclude_roles=[str(r).casefold() for r in _as_list(raw.get("exclude_role"))],
            class_names=class_names,
            index=int(raw.get("index", 0)),
            scope=str(raw.get("scope", "auto")).casefold(),
            prefer_region=str(prefer.get("region", raw.get("region", "")) or "").casefold(),
            exact=bool(raw.get("exact", False)),
            enabled=bool(raw.get("enabled", True)),
            allow_relaxed=bool(raw.get("allow_relaxed", True)),
            min_size=(int(min_size[0]), int(min_size[1])) if min_size else None,
            within=raw.get("within"),
            raw=original,
        )

    def describe(self) -> str:
        parts = []
        if self.names:
            parts.append(f"names={self.names}")
        if self.automation_ids:
            parts.append(f"automation_id={self.automation_ids}")
        if self.regexes:
            parts.append(f"regex={[r.pattern for r in self.regexes]}")
        if self.role:
            parts.append(f"role={self.role}")
        return " ".join(parts) or "any control"


@dataclass
class Match:
    control: Any
    score: int
    strategy: str
    box: list[int]
    name: str
    control_type: str
    relaxed: bool = False
    offscreen: bool = False
    root_name: str = ""

    def point(self, anchor: Any = "center") -> list[int]:
        return anchor_point(self.box, anchor)

    def info(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "control_type": self.control_type,
            "box": self.box,
            "strategy": self.strategy,
            "score": self.score,
            "window": self.root_name,
        }


class Locator:
    def __init__(self, runner: Any):
        self.runner = runner

    @property
    def uia(self) -> Any:
        return self.runner.uia

    @property
    def cfg(self) -> Any:
        return self.runner.config

    # ----------------------------------------------------------------- scan
    @staticmethod
    def _evaluate(q: Query, name: str, automation_id: str) -> tuple[int, str] | None:
        lowered = name.strip().casefold()
        best: tuple[int, str] | None = None

        def keep(hit: tuple[int, str]) -> None:
            nonlocal best
            if best is None or hit[0] < best[0]:
                best = hit

        for wanted in q.names:
            if lowered == wanted:
                keep((0, "exact_name"))
            elif not q.exact and wanted in lowered:
                keep((10 + len(lowered) - len(wanted), "contains_name"))
        if automation_id:
            lowered_id = automation_id.casefold()
            if any(lowered_id == wanted for wanted in q.automation_ids):
                keep((0, "automation_id"))
        if name and any(rx.search(name) for rx in q.regexes):
            keep((5, "regex"))
        if not (q.names or q.automation_ids or q.regexes):
            keep((20, "role_only"))
        return best

    def scan(
        self,
        q: Query,
        roots: Sequence[Any],
        *,
        relaxed: bool = False,
        require_visible: bool = True,
        deadline: float | None = None,
    ) -> list[Match]:
        uia, cfg = self.uia, self.cfg
        found: list[Match] = []
        role = "" if relaxed else q.role
        cheap = bool(q.names) and not q.automation_ids and not q.regexes
        for root in roots:
            root_box = uia.box(root)
            root_name = uia.text(root, "Name")
            for control, _depth in uia.walk(
                root, max_nodes=cfg.search_max_nodes, max_depth=cfg.search_max_depth, deadline=deadline
            ):
                name = uia.text(control, "Name")
                if cheap:
                    lowered = name.strip().casefold()
                    if not any(wanted in lowered for wanted in q.names):
                        continue
                automation_id = uia.text(control, "AutomationId") if q.automation_ids else ""
                hit = self._evaluate(q, name, automation_id)
                if hit is None:
                    continue
                control_type = uia.text(control, "ControlTypeName").casefold()
                if role and role not in control_type:
                    continue
                if any(excluded in control_type for excluded in q.exclude_roles):
                    continue
                if q.class_names and uia.text(control, "ClassName").casefold() not in q.class_names:
                    continue
                if q.enabled:
                    try:
                        if not control.IsEnabled:
                            continue
                    except Exception:  # noqa: BLE001, S112
                        continue
                box = uia.box(control)
                if not box_valid(box):
                    continue
                width, height = box_size(box)
                if q.min_size and (width < q.min_size[0] or height < q.min_size[1]):
                    continue
                score, strategy = hit
                offscreen = uia.is_offscreen(control) or (box_valid(root_box) and not box_intersects(box, root_box))
                if offscreen and require_visible:
                    continue
                if offscreen:
                    score += 300
                if any(role in control_type for role in ("group", "pane", "header", "statusbar")):
                    score += 100
                elif any(role in control_type for role in ("listitem", "button", "edit")):
                    score -= 5
                if q.prefer_region and box_valid(root_box) and not in_region(box, root_box, q.prefer_region):
                    score += 200
                if relaxed:
                    score += 50
                    strategy += "+relaxed_role"
                found.append(
                    Match(
                        control=control, score=score, strategy=strategy, box=box, name=name,
                        control_type=control_type, relaxed=relaxed, offscreen=offscreen, root_name=root_name,
                    )
                )
            if found:
                break
        found.sort(key=lambda match: match.score)
        return found

    @staticmethod
    def _pick(q: Query, matches: list[Match]) -> Match:
        best = [m for m in matches if m.score == matches[0].score]
        if q.index < 0 or q.index >= len(best):
            raise TargetNotFound(f"Target {q.describe()} has {len(best)} equally ranked matches, not index {q.index}.")
        return best[q.index]

    def _roots(self, q: Query) -> list[Any]:
        if q.within is not None:
            container = self.find_once(q.within)
            return [container.control] if container is not None else []
        return self.runner.roots_for(q.scope)

    def _search(self, q: Query, require_visible: bool, budget: float) -> Match | None:
        roots = self._roots(q)
        if not roots:
            return None
        deadline = time.monotonic() + budget
        matches = self.scan(q, roots, relaxed=False, require_visible=require_visible, deadline=deadline)
        if not matches and q.role and q.allow_relaxed:
            matches = self.scan(q, roots, relaxed=True, require_visible=require_visible, deadline=deadline)
        return self._pick(q, matches) if matches else None

    # ------------------------------------------------------------ public API
    def find_once(self, raw: Any, *, require_visible: bool = True) -> Match | None:
        """One scan, no waiting. Returns None when nothing matches."""
        q = Query.parse(raw)
        try:
            return self._search(q, require_visible, self.cfg.search_budget_s)
        except TargetNotFound:
            return None

    def resolve(self, raw: Any, *, timeout: float | None = None, require_visible: bool = True) -> Match:
        """Poll until the target shows up or ``timeout`` seconds pass (default: config.resolve_timeout)."""
        q = Query.parse(raw)
        limit = self.cfg.resolve_timeout if timeout is None else timeout
        end = time.monotonic() + max(0.0, limit)
        while True:
            match = self._search(q, require_visible, self.cfg.search_budget_s)
            if match is not None:
                return match
            if time.monotonic() >= end:
                break
            time.sleep(self.cfg.poll_interval)
        raise TargetNotFound(
            f"No visible UI element matched {q.describe()}. Nearby accessible names: {self.nearby_names(q)}",
            hint="Run with --dump-ui to see the real element names on this machine and update the task.",
        )

    def wait_for(self, raw: Any, timeout: float = 5.0, *, require_visible: bool = True) -> Match | None:
        """Like ``resolve`` but returns None instead of raising."""
        try:
            return self.resolve(raw, timeout=timeout, require_visible=require_visible)
        except TargetNotFound:
            return None

    def nearby_names(self, q: Query, limit: int = 8) -> list[str]:
        seen: list[str] = []
        try:
            roots = self._roots(q)
        except Exception:  # noqa: BLE001
            roots = []
        for root in roots[:1]:
            for control, _depth in self.uia.walk(root, max_nodes=400, max_depth=7, deadline=time.monotonic() + 2.0):
                name = self.uia.text(control, "Name").strip()
                if name and name not in seen:
                    seen.append(name)
        close = [n for n in seen if any(term in n.casefold() for term in q.names)]
        return (close or seen)[:limit]

    def point_for(self, raw: Any) -> tuple[list[int], list[int] | None]:
        """(point, box) for any kind of target, including the non-element ones."""
        runner = self.runner
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            return [int(raw[0]), int(raw[1])], None
        if isinstance(raw, dict):
            if "x" in raw and "y" in raw:
                return [int(raw["x"]), int(raw["y"])], None
            if "relative_to" in raw:
                rel = _normalized(raw.get("relative_point"), "relative_point")
                match = self.resolve(raw["relative_to"])
                if not box_valid(match.box):
                    raise TargetNotFound("Relative click target has no visible area.")
                return denormalize(rel, match.box), match.box
            if "window_point" in raw:
                rel = _normalized(raw["window_point"], "window_point")
                box = runner.window_box()
                return denormalize(rel, box), box
            if "slide_point" in raw or "placeholder" in raw:
                special = runner.adapter.resolve_special_target(runner, raw)
                if special is None:
                    raise ValueError(f"The active app ({runner.adapter.name}) cannot resolve {raw}.")
                return special
        match = self.resolve(raw)
        return match.point(), match.box

    # ---------------------------------------------------------------- tiles
    def tiles_in(
        self,
        root: Any,
        *,
        roles: Sequence[str] = ("button", "listitem"),
        min_size: tuple[int, int] = (55, 40),
        clip: Sequence[int] | None = None,
        max_nodes: int = 600,
        max_depth: int = 8,
    ) -> list[dict[str, Any]]:
        """Clickable gallery-like tiles below ``root``: dicts with control, name, box, selected."""
        uia = self.uia
        tiles: list[dict[str, Any]] = []
        seen = set()
        for control, _depth in uia.walk(root, max_nodes=max_nodes, max_depth=max_depth, deadline=time.monotonic() + 4.0):
            control_type = uia.text(control, "ControlTypeName").casefold()
            if not any(role in control_type for role in roles):
                continue
            box = uia.box(control)
            width, height = box_size(box)
            if width < min_size[0] or height < min_size[1]:
                continue
            if clip is not None and (box[0] < clip[0] or box[1] < clip[1] or box[2] > clip[2] or box[3] > clip[3]):
                continue
            if tuple(box) in seen:
                continue
            seen.add(tuple(box))
            tiles.append({"control": control, "name": uia.text(control, "Name"), "box": box, "selected": uia.selected(control)})
        return tiles

    @staticmethod
    def tile_groups(tiles: Sequence[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        """Group tiles of (almost) equal size; a gallery is the biggest such group."""
        groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for tile in tiles:
            width, height = box_size(tile["box"])
            groups.setdefault((round(width / 6), round(height / 6)), []).append(tile)
        usable = [group for group in groups.values() if len(group) >= 2]
        usable.sort(key=lambda g: (len(g), box_size(g[0]["box"])[0] * box_size(g[0]["box"])[1]), reverse=True)
        return usable


def _normalized(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{label} must contain normalized [x, y] values.")
    x, y = float(value[0]), float(value[1])
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError(f"{label} coordinates must be between 0 and 1.")
    return x, y
