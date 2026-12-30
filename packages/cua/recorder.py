"""Dataset recorder. One run = one folder:

    dataset/<task_id>/<run_id>/
        run.json            goal, values, environment, initial observation   (same keys as before + extras)
        trajectory.jsonl    one JSON object per step                           (same keys as before + extras)
        summary.json        status, step count, fallback counts
        0000.png            first screenshot
        0001_before.png     screenshot before step 1 (pointer drawn in)
        0001_after.png      screenshot after step 1
        0001_annotated.png  debug overlay (target box, pointer trail, click ripple)   [optional]
        run.log             what the runner did and why
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import cursor as cursor_tools
from . import winapi
from .config import FRAMEWORK_VERSION


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if isinstance(obj, bytes):
        return obj.decode("utf-8", "replace")
    return str(obj)


class Recorder:
    def __init__(self, runner: Any):
        self.runner = runner
        self.run_dir: Path | None = None
        self.trajectory_path: Path | None = None
        self.run_id = ""
        self.active = False
        self.baseline: Any = None  # downscaled grayscale of the last "before" screenshot
        self._handler: logging.Handler | None = None
        self.counters: dict[str, int] = {"steps": 0, "failed_steps": 0, "fallback_steps": 0, "non_human_steps": 0}

    # ------------------------------------------------------------ lifecycle
    def begin(self) -> Path:
        runner, cfg = self.runner, self.runner.config
        started = datetime.now(UTC)
        self.run_id = started.strftime("%Y%m%dT%H%M%S_%fZ")
        self.run_dir = cfg.dataset_root / runner.task_id / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=False)
        self.trajectory_path = self.run_dir / "trajectory.jsonl"
        self.counters = {key: 0 for key in self.counters}
        self._attach_log()

        initial = f"0000.{cfg.image_format}"
        raw = self.capture()
        self.save(raw, initial, runner.input.position(), winapi.cursor_shape())
        self.set_baseline(raw)
        metadata = {
            "goal": runner.goal,
            "task_id": runner.task_id,
            "run_id": self.run_id,
            "started_utc": started.isoformat(),
            "values": runner.task_values,
            "initial_screenshot": initial,
            "initial_observation": runner.observe(),
            "framework_version": FRAMEWORK_VERSION,
            "app": runner.adapter.name,
            "input_backend": runner.input.backend_name,
            "environment": winapi.environment_info(),
            "policy": asdict(runner.policy),
            "config": cfg.public_dict(),
        }
        (self.run_dir / "run.json").write_text(
            json.dumps(metadata, ensure_ascii=True, indent=2, default=_json_default), encoding="utf-8"
        )
        self.active = True
        return self.run_dir

    def _attach_log(self) -> None:
        assert self.run_dir is not None
        handler = logging.FileHandler(self.run_dir / "run.log", encoding="utf-8", errors="backslashreplace")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.runner.log.addHandler(handler)
        self._handler = handler

    def close(self) -> None:
        self.active = False
        if self._handler is not None:
            self.runner.log.removeHandler(self._handler)
            self._handler.close()
            self._handler = None

    def finish(self, status: str, **extra: Any) -> None:
        if self.run_dir is None:
            return
        summary = {
            "goal": self.runner.goal,
            "task_id": self.runner.task_id,
            "status": status,
            "steps": self.runner.step_number,
            "finished_utc": datetime.now(UTC).isoformat(),
            "app": self.runner.adapter.name if self.runner.adapter else None,
            "pure_human_like": self.counters["non_human_steps"] == 0,
            **self.counters,
            **extra,
        }
        (self.run_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=True, indent=2, default=_json_default), encoding="utf-8"
        )

    # ------------------------------------------------------------ screenshots
    def capture(self) -> Any:
        if not self.runner.config.capture_screenshots:
            return None
        try:
            return self.runner.input.screenshot().convert("RGB")
        except Exception as exc:  # noqa: BLE001
            self.runner.log.warning("screenshot failed: %s", exc)
            return None

    def save(self, image: Any, filename: str, pointer_xy: Sequence[int] | None = None, shape: str = "arrow") -> str | None:
        """Save a screenshot with the pointer painted in. Never raises."""
        if image is None or self.run_dir is None:
            return None
        try:
            picture = image
            if self.runner.config.draw_cursor:
                picture = image.copy()
                cursor_tools.draw_cursor(picture, pointer_xy, shape)
            picture.save(self.run_dir / filename)
            return filename
        except Exception as exc:  # noqa: BLE001
            self.runner.log.warning("could not save %s: %s", filename, exc)
            return None

    def save_annotated(
        self,
        image: Any,
        filename: str,
        *,
        pointer_xy: Sequence[int] | None = None,
        shape: str = "arrow",
        target_box: Any = None,
        path: Any = None,
        click_xy: Sequence[int] | None = None,
        label: str | None = None,
    ) -> str | None:
        if image is None or self.run_dir is None:
            return None
        try:
            picture = image.copy()
            box = target_box if isinstance(target_box, (list, tuple)) and len(target_box) == 4 and not isinstance(target_box[0], dict) else None
            cursor_tools.draw_annotations(picture, pointer=pointer_xy, target_box=box, path=path, click_xy=click_xy, label=label)
            cursor_tools.draw_cursor(picture, pointer_xy, shape)
            picture.save(self.run_dir / filename)
            return filename
        except Exception as exc:  # noqa: BLE001
            self.runner.log.warning("could not save %s: %s", filename, exc)
            return None

    def set_baseline(self, image: Any) -> None:
        try:
            self.baseline = cursor_tools.to_gray_small(image) if image is not None else None
        except Exception:  # noqa: BLE001
            self.baseline = None

    # ------------------------------------------------------------ trajectory
    def append(self, record: dict[str, Any]) -> None:
        if self.trajectory_path is None:
            return
        self.counters["steps"] += 1
        if not record.get("ok", True):
            self.counters["failed_steps"] += 1
        if record.get("fallback"):
            self.counters["fallback_steps"] += 1
        if record.get("human_like") is False:
            self.counters["non_human_steps"] += 1
        with self.trajectory_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=True, default=_json_default) + "\n")
            stream.flush()
