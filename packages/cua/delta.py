"""8x8 tiled dual-threshold delta encoder for continuous desktop streaming.

Experimental Skydive-beta module: detects subtle UI updates (small button state
transitions) while skipping redundant frames and masking high-frequency noise
tiles such as blinking carets or the system clock. Uses stdlib only.
"""

from __future__ import annotations

import hashlib
import zlib
from dataclasses import dataclass


@dataclass(frozen=True)
class PixelBBox:
    """Axis-aligned pixel bounding box."""

    x: int
    y: int
    w: int
    h: int

    def intersects(self, other: PixelBBox) -> bool:
        return not (
            self.x + self.w <= other.x
            or other.x + other.w <= self.x
            or self.y + self.h <= other.y
            or other.y + other.h <= self.y
        )


@dataclass(frozen=True)
class DeltaResult:
    """Outcome of encoding a single raw RGB/RGBA framebuffer."""

    sent: bool
    is_keyframe: bool
    payload: bytes
    changed_tile_count: int
    global_diff_ratio: float


def hash_bbox_region(
    pixels: bytes | bytearray | memoryview,
    *,
    width: int,
    height: int,
    channels: int,
    bbox: PixelBBox,
) -> bytes:
    """Return a fast deterministic blake2b digest for a widget's pixel region."""
    h = hashlib.blake2b(digest_size=8)
    row_stride = width * channels
    x0 = max(0, bbox.x) * channels
    x1 = min(width, bbox.x + bbox.w) * channels
    y0 = max(0, bbox.y)
    y1 = min(height, bbox.y + bbox.h)
    view = memoryview(pixels)
    for y in range(y0, y1):
        base = y * row_stride
        h.update(view[base + x0 : base + x1])
    return h.digest()


class TiledDeltaEncoder:
    """G x G tiled dual-threshold delta encoder with ignore mask and keyframe heartbeat."""

    def __init__(
        self,
        *,
        grid_x: int = 8,
        grid_y: int = 8,
        tile_diff_threshold: float = 0.02,
        global_diff_threshold: float = 0.05,
        keyframe_interval_frames: int = 60,
        keyframe_max_ms: float = 2000.0,
        ignore_mask_tiles: set[tuple[int, int]] | None = None,
    ) -> None:
        self.grid_x = max(1, grid_x)
        self.grid_y = max(1, grid_y)
        self.tile_diff_threshold = tile_diff_threshold
        self.global_diff_threshold = global_diff_threshold
        self.keyframe_interval_frames = max(1, keyframe_interval_frames)
        self.keyframe_max_ms = keyframe_max_ms
        # Default ignores the top-right corner tile (typically clock/indicator).
        self.ignore_mask_tiles: set[tuple[int, int]] = (
            set(ignore_mask_tiles)
            if ignore_mask_tiles is not None
            else {(self.grid_x - 1, 0)}
        )

        self._prev_tile_hashes: dict[tuple[int, int], bytes] = {}
        self._prev_tile_bytes: dict[tuple[int, int], bytes] = {}
        self._frames_since_keyframe = 0
        self._last_keyframe_ms = -1e9
        self._last_dims: tuple[int, int, int] | None = None

        self.frames_captured = 0
        self.frames_sent = 0
        self.frames_skipped = 0
        self.keyframes_sent = 0
        self.bytes_sent_total = 0

    def _extract_tile(
        self,
        view: memoryview,
        *,
        width: int,
        height: int,
        channels: int,
        tx: int,
        ty: int,
    ) -> bytes:
        row_stride = width * channels
        tile_w = width // self.grid_x
        tile_h = height // self.grid_y
        x0 = tx * tile_w * channels
        x1 = (width if tx == self.grid_x - 1 else (tx + 1) * tile_w) * channels
        y0 = ty * tile_h
        y1 = height if ty == self.grid_y - 1 else (ty + 1) * tile_h
        return b"".join(bytes(view[y * row_stride + x0 : y * row_stride + x1]) for y in range(y0, y1))

    def encode(
        self,
        pixels: bytes | bytearray,
        *,
        width: int,
        height: int,
        channels: int = 3,
        timestamp_ms: float = 0.0,
        force_keyframe: bool = False,
    ) -> DeltaResult:
        """Encode a raw frame, returning whether to send it and the compressed payload."""
        self.frames_captured += 1
        view = memoryview(pixels)
        dims = (width, height, channels)

        need_keyframe = (
            force_keyframe
            or not self._prev_tile_hashes
            or self._last_dims != dims
            or self._frames_since_keyframe >= self.keyframe_interval_frames
            or (timestamp_ms - self._last_keyframe_ms) >= self.keyframe_max_ms
        )

        if need_keyframe:
            payload = zlib.compress(bytes(view), level=3)
            self._prev_tile_bytes.clear()
            self._prev_tile_hashes.clear()
            for ty in range(self.grid_y):
                for tx in range(self.grid_x):
                    tbytes = self._extract_tile(
                        view, width=width, height=height, channels=channels, tx=tx, ty=ty
                    )
                    self._prev_tile_bytes[(tx, ty)] = tbytes
                    self._prev_tile_hashes[(tx, ty)] = hashlib.blake2b(tbytes, digest_size=8).digest()
            self._last_dims = dims
            self._frames_since_keyframe = 0
            self._last_keyframe_ms = timestamp_ms
            self.frames_sent += 1
            self.keyframes_sent += 1
            self.bytes_sent_total += len(payload)
            return DeltaResult(
                sent=True,
                is_keyframe=True,
                payload=payload,
                changed_tile_count=self.grid_x * self.grid_y,
                global_diff_ratio=1.0,
            )

        changed_tiles: list[bytes] = []
        changed_bytes = 0
        total_checked_bytes = 0

        for ty in range(self.grid_y):
            for tx in range(self.grid_x):
                if (tx, ty) in self.ignore_mask_tiles:
                    continue
                tbytes = self._extract_tile(
                    view, width=width, height=height, channels=channels, tx=tx, ty=ty
                )
                total_checked_bytes += len(tbytes)
                digest = hashlib.blake2b(tbytes, digest_size=8).digest()
                if digest != self._prev_tile_hashes.get((tx, ty)):
                    prev_bytes = self._prev_tile_bytes.get((tx, ty), b"")
                    diff_count = sum(1 for a, b in zip(tbytes, prev_bytes, strict=False) if a != b)
                    if len(tbytes) > len(prev_bytes):
                        diff_count += len(tbytes) - len(prev_bytes)
                    tile_ratio = diff_count / max(1, len(tbytes))
                    if tile_ratio >= self.tile_diff_threshold:
                        changed_tiles.append(tbytes)
                        changed_bytes += diff_count
                    self._prev_tile_bytes[(tx, ty)] = tbytes
                    self._prev_tile_hashes[(tx, ty)] = digest

        global_ratio = changed_bytes / max(1, total_checked_bytes)
        if changed_tiles or global_ratio >= self.global_diff_threshold:
            payload = zlib.compress(b"".join(changed_tiles), level=3)
            self.frames_sent += 1
            self._frames_since_keyframe += 1
            self.bytes_sent_total += len(payload)
            return DeltaResult(
                sent=True,
                is_keyframe=False,
                payload=payload,
                changed_tile_count=len(changed_tiles),
                global_diff_ratio=global_ratio,
            )

        self.frames_skipped += 1
        self._frames_since_keyframe += 1
        return DeltaResult(
            sent=False,
            is_keyframe=False,
            payload=b"",
            changed_tile_count=0,
            global_diff_ratio=0.0,
        )
