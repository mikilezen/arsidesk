"""Tool router connecting the ArsiDesk executor to packages/cua (office_cua / ACIP)."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Any

from arsidesk.agent.schemas import ProposedAction


def _default_trace_root() -> str:
    return os.getenv("ARSIDESK_TRACE_DIR", "").strip() or "trace"


def _load_cua_bridge(trace_root: str | None = None) -> Any:
    """Import ACIPToolBridge and Runner from packages/cua without violating agent boundaries."""
    repo_root = Path(__file__).resolve().parents[5]
    packages_dir = repo_root / "packages"
    if str(packages_dir) not in sys.path:
        sys.path.insert(0, str(packages_dir))
    from cua.acip import ACIPToolBridge
    from cua.config import RunnerConfig
    from cua.runner import Runner

    config = RunnerConfig(
        dataset_root=Path(trace_root or _default_trace_root()),
        capture_screenshots=False,
        annotate=False,
        draw_cursor=False,
        observe="full",
    )
    runner = Runner(config=config)
    return ACIPToolBridge(runner)


class ToolRouter:
    """Routes authorized actions and observation requests to ACIPToolBridge."""

    def __init__(
        self,
        bridge: Any | None = None,
        *,
        trace_root: str | None = None,
        dataset_root: str | None = None,
    ) -> None:
        self._bridge = bridge
        self._trace_root = trace_root or dataset_root or _default_trace_root()

    @property
    def bridge(self) -> Any:
        if self._bridge is None:
            self._bridge = _load_cua_bridge(self._trace_root)
        return self._bridge

    def describe(self) -> dict[str, Any]:
        return self.bridge.call("computer.describe", {})

    def observe(
        self,
        *,
        app: str | None = None,
        light: bool = False,
        include_screenshot: bool = False,
    ) -> dict[str, Any]:
        """Scrape UI tree and document content without capturing screenshots by default."""
        args: dict[str, Any] = {"light": light, "include_screenshot": include_screenshot}
        if app:
            args["app"] = app
        return self.bridge.call("computer.observe", args)

    def execute_action(
        self,
        action: ProposedAction,
        *,
        expected_observation_id: str | None = None,
    ) -> dict[str, Any]:
        step: dict[str, Any] = {"type": action.operation}
        if action.target is not None:
            step["target"] = action.target
        if action.reason:
            step["label"] = action.reason
        step.update(action.parameters or {})

        params: dict[str, Any] = {
            "task": {
                "task_id": f"task-{uuid.uuid4().hex[:8]}",
                "app": action.app,
                "goal": action.reason or action.operation,
                "values": {},
                "actions": [step],
            },
            "include_screenshot": False,
            "finish": True,
        }
        if (
            expected_observation_id
            and action.operation.casefold() not in {"open_app", "launch_process", "wait", "checkpoint"}
        ):
            params["expected_observation_id"] = expected_observation_id
        return self.bridge.call("computer.perform", params)
