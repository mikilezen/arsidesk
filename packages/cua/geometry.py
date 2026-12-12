"""Small geometry helpers. A *box* is always [left, top, right, bottom] in screen pixels."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

Box = list[int]
Point = list[int]

#: Fractions of a window: (left, top, right, bottom). Used by the ``prefer: {"region": ...}`` hint.
REGIONS = {
    "left": (0.0, 0.0, 0.35, 1.0),
    "right": (0.65, 0.0, 1.0, 1.0),
    "top": (0.0, 0.0, 1.0, 0.25),
    "bottom": (0.0, 0.75, 1.0, 1.0),
    "center": (0.25, 0.2, 0.75, 0.8),
    "top_left": (0.0, 0.0, 0.5, 0.5),
    "top_right": (0.5, 0.0, 1.0, 0.5),
    "bottom_left": (0.0, 0.5, 0.5, 1.0),
    "bottom_right": (0.5, 0.5, 1.0, 1.0),
}


def box_from_rect(rect: Any) -> Box:
    """Accept a uiautomation Rect, a 4-sequence or anything with left/top/right/bottom."""
    if isinstance(rect, (list, tuple)) and len(rect) == 4:
        return [int(v) for v in rect]
    return [int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)]


def box_size(box: Sequence[int]) -> tuple[int, int]:
    return box[2] - box[0], box[3] - box[1]


def box_valid(box: Sequence[int]) -> bool:
    return box[2] > box[0] and box[3] > box[1]


def box_center(box: Sequence[int]) -> Point:
    return [round((box[0] + box[2]) / 2), round((box[1] + box[3]) / 2)]


def box_contains(box: Sequence[int], point: Sequence[int]) -> bool:
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def box_intersects(a: Sequence[int], b: Sequence[int]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def clamp_point(point: Sequence[int], box: Sequence[int], margin: int = 0) -> Point:
    x = min(max(int(point[0]), box[0] + margin), box[2] - margin)
    y = min(max(int(point[1]), box[1] + margin), box[3] - margin)
    return [x, y]


def anchor_point(box: Sequence[int], anchor: Any = "center") -> Point:
    """Click point inside a box. ``left``/``right`` match the original runner exactly."""
    left, top, right, bottom = box
    middle_y = int((top + bottom) / 2)
    if isinstance(anchor, (list, tuple)) and len(anchor) == 2:
        fx, fy = float(anchor[0]), float(anchor[1])
        return [round(left + fx * (right - left)), round(top + fy * (bottom - top))]
    if anchor == "left":
        return [int(left + min(12, (right - left) // 4)), middle_y]
    if anchor == "right":
        return [int(right - 8), middle_y]
    if anchor == "top":
        return [int((left + right) / 2), int(top + min(10, (bottom - top) // 4))]
    if anchor == "bottom":
        return [int((left + right) / 2), int(bottom - min(10, (bottom - top) // 4))]
    return [int((left + right) / 2), middle_y]


def normalize(point: Sequence[float], box: Sequence[int]) -> list[float]:
    width, height = max(1, box[2] - box[0]), max(1, box[3] - box[1])
    return [round((point[0] - box[0]) / width, 4), round((point[1] - box[1]) / height, 4)]


def denormalize(rel: Sequence[float], box: Sequence[int]) -> Point:
    return [round(box[0] + rel[0] * (box[2] - box[0])), round(box[1] + rel[1] * (box[3] - box[1]))]


def region_box(outer: Sequence[int], region: str) -> Box | None:
    fractions = REGIONS.get(str(region).casefold())
    if fractions is None:
        return None
    left, top, right, bottom = outer
    width, height = right - left, bottom - top
    return [
        round(left + fractions[0] * width),
        round(top + fractions[1] * height),
        round(left + fractions[2] * width),
        round(top + fractions[3] * height),
    ]


def in_region(box: Sequence[int], outer: Sequence[int], region: str) -> bool:
    target = region_box(outer, region)
    return target is not None and box_contains(target, box_center(box))


def reading_order(boxes: Sequence[Sequence[int]], row_tolerance: int = 14) -> list[int]:
    """Indexes of ``boxes`` sorted top-to-bottom, left-to-right (rows tolerate small offsets)."""
    indexed = sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0]))
    rows: list[list[int]] = []
    for index in indexed:
        if rows and abs(boxes[index][1] - boxes[rows[-1][0]][1]) <= row_tolerance:
            rows[-1].append(index)
        else:
            rows.append([index])
    ordered: list[int] = []
    for row in rows:
        ordered.extend(sorted(row, key=lambda i: boxes[i][0]))
    return ordered
