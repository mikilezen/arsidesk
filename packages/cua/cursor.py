"""Draw the mouse pointer (and optional debug marks) into screenshots.

Screen grabs do not contain the real pointer, so we paint it ourselves. The glyph follows the real
cursor shape (arrow, text I-beam, hand, ...), which tells a model what the pointer is hovering over.
PIL is imported lazily so the rest of the package works without it.
"""

from __future__ import annotations

from typing import Any, List, Optional, Sequence, Tuple


def _arrow(x: int, y: int) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    outline = [(x, y), (x, y + 19), (x + 5, y + 14), (x + 9, y + 23), (x + 13, y + 21), (x + 9, y + 12), (x + 16, y + 12)]
    fill = [(x + 2, y + 4), (x + 2, y + 14), (x + 6, y + 11), (x + 10, y + 19), (x + 11, y + 18), (x + 7, y + 10), (x + 13, y + 10)]
    return outline, fill


def _hand(x: int, y: int) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    outline = [
        (x + 2, y), (x + 6, y), (x + 6, y + 9), (x + 8, y + 7), (x + 11, y + 8), (x + 13, y + 10),
        (x + 16, y + 11), (x + 16, y + 18), (x + 13, y + 23), (x + 4, y + 23), (x, y + 15), (x + 2, y + 14),
    ]
    fill = [
        (x + 3, y + 2), (x + 5, y + 2), (x + 5, y + 12), (x + 7, y + 10), (x + 10, y + 11), (x + 12, y + 13),
        (x + 14, y + 14), (x + 14, y + 18), (x + 12, y + 21), (x + 5, y + 21), (x + 2, y + 15), (x + 3, y + 14),
    ]
    return outline, fill


def draw_cursor(image: Any, xy: Optional[Sequence[int]], shape: str = "arrow") -> Any:
    """Paint the pointer onto ``image`` (mutates and returns it). ``hidden`` draws nothing."""
    if xy is None or shape == "hidden":
        return image
    from PIL import ImageDraw

    x = max(0, min(image.width - 1, int(xy[0])))
    y = max(0, min(image.height - 1, int(xy[1])))
    draw = ImageDraw.Draw(image)
    if shape == "ibeam":
        draw.line([(x, y - 10), (x, y + 10)], fill="white", width=5)
        draw.line([(x - 4, y - 10), (x + 4, y - 10)], fill="white", width=4)
        draw.line([(x - 4, y + 10), (x + 4, y + 10)], fill="white", width=4)
        draw.line([(x, y - 9), (x, y + 9)], fill="black", width=2)
        draw.line([(x - 3, y - 10), (x + 3, y - 10)], fill="black", width=1)
        draw.line([(x - 3, y + 10), (x + 3, y + 10)], fill="black", width=1)
    elif shape == "hand":
        outline, fill = _hand(x, y)
        draw.polygon(outline, fill="black")
        draw.polygon(fill, fill="white")
    elif shape in ("wait", "appstarting"):
        draw.ellipse([x - 9, y - 9, x + 9, y + 9], outline="black", width=4)
        draw.ellipse([x - 7, y - 7, x + 7, y + 7], outline="white", width=2)
    elif shape == "cross":
        draw.line([(x - 10, y), (x + 10, y)], fill="white", width=4)
        draw.line([(x, y - 10), (x, y + 10)], fill="white", width=4)
        draw.line([(x - 9, y), (x + 9, y)], fill="black", width=1)
        draw.line([(x, y - 9), (x, y + 9)], fill="black", width=1)
    elif shape.startswith("size_"):
        horizontal = shape in ("size_we", "size_all")
        vertical = shape in ("size_ns", "size_all")
        for flag, a, b in ((horizontal, (x - 11, y), (x + 11, y)), (vertical, (x, y - 11), (x, y + 11))):
            if flag:
                draw.line([a, b], fill="white", width=5)
                draw.line([a, b], fill="black", width=2)
        if shape in ("size_nwse", "size_nesw"):
            sign = 1 if shape == "size_nwse" else -1
            a, b = (x - 9, y - 9 * sign), (x + 9, y + 9 * sign)
            draw.line([a, b], fill="white", width=5)
            draw.line([a, b], fill="black", width=2)
    else:  # arrow, custom, unknown, help, no ...
        outline, fill = _arrow(x, y)
        draw.polygon(outline, fill="white")
        draw.polygon(fill, fill="black")
    return image


def draw_annotations(
    image: Any,
    *,
    pointer: Optional[Sequence[int]] = None,
    target_box: Optional[Sequence[int]] = None,
    path: Optional[Sequence[Any]] = None,
    click_xy: Optional[Sequence[int]] = None,
    label: Optional[str] = None,
) -> Any:
    """Debug overlay: red target box, blue pointer trail, orange click ripple, label text."""
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    if target_box and len(target_box) == 4 and all(isinstance(v, (int, float)) for v in target_box):
        draw.rectangle([target_box[0], target_box[1], target_box[2], target_box[3]], outline=(230, 40, 40), width=3)
    if path:
        points = []
        for item in path:
            try:
                points.append((int(item[0]), int(item[1])))
            except (TypeError, ValueError, IndexError, KeyError):
                continue
        if len(points) >= 2:
            draw.line(points, fill=(40, 110, 230), width=2)
        for px, py in points[:: max(1, len(points) // 12)]:
            draw.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(40, 110, 230))
    if click_xy:
        cx, cy = int(click_xy[0]), int(click_xy[1])
        for radius, width in ((20, 3), (12, 3), (4, 4)):
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=(255, 150, 0), width=width)
    if label:
        text = str(label)[:120]
        draw.rectangle([0, 0, 8 + 7 * len(text), 18], fill=(0, 0, 0))
        draw.text((4, 3), text, fill=(255, 255, 255))
    return image


def to_gray_small(image: Any, factor: int = 4) -> Any:
    """Downscaled grayscale copy used for cheap brightness comparisons."""
    gray = image.convert("L")
    return gray.resize((max(1, gray.width // factor), max(1, gray.height // factor)))


def mean_luminance(gray_small: Any, box: Optional[Sequence[int]], factor: int = 4) -> float:
    """Average brightness (0-255) of ``box`` (screen pixels) inside a ``to_gray_small`` image."""
    from PIL import ImageStat

    if box is not None:
        left = max(0, int(box[0] // factor))
        top = max(0, int(box[1] // factor))
        right = min(gray_small.width, max(left + 1, int(box[2] // factor)))
        bottom = min(gray_small.height, max(top + 1, int(box[3] // factor)))
        gray_small = gray_small.crop((left, top, right, bottom))
    return float(ImageStat.Stat(gray_small).mean[0])
