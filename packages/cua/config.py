"""Configuration and safety policy for the runner."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

FRAMEWORK_VERSION = "2.0.0"

#: UI labels the framework itself needs. Add other languages through RunnerConfig.names,
#: for example RunnerConfig(names={"start": ["Démarrer"]}).
DEFAULT_NAMES: dict[str, list[str]] = {
    "start": ["Start"],
    "start_search": ["Search box", "Search", "Type here to search"],
    "close": ["Close"],
    "file": ["File Tab", "File"],
    "save_as": ["Save As", "Save as"],
    "browse": ["Browse"],
    "filename": ["File name:", "File name", "Name"],
    "save": ["Save"],
    "settings_search": ["Find a setting"],
}


@dataclass
class Policy:
    """What the runner may do. Keyboard shortcuts are allowed; clipboard and COM writes remain disabled."""

    pointer_only: bool = False              # modifier-key shortcuts are allowed; clipboard and COM remain separately controlled
    allow_com_write: bool = False           # COM is a read-only observer unless you flip this
    allow_nonhuman_fallbacks: bool = False  # URI / process launches when the mouse route fails
    allow_overwrite: bool = False           # allow the save action to replace an existing file
    auto_dismiss_dialogs: bool = False      # let adapters close known blocking dialogs


@dataclass
class RunnerConfig:
    dataset_root: Path = Path("trace")
    typing_interval: float = 0.035
    wait_timeout: float = 15.0        # maximum app/window launch wait
    app_search_timeout: float = 10.0  # maximum wait for a Start search result
    app_result_settle_seconds: float = 0.6  # let the visible search result settle before activation
    app_activation_timeout: float = 1.5  # short first wait after a single click before retrying
    resolve_timeout: float = 4.0      # polling budget for one UI target
    search_budget_s: float = 3.0      # budget for one tree scan
    poll_interval: float = 0.25
    time_scale: float = 1.0           # multiplies deliberate sleeps; 0 = no waiting (tests)
    post_action_wait: float = 0.2
    observe: str = "full"             # full | light | none
    snapshot_max_nodes: int = 250
    snapshot_max_depth: int = 8
    snapshot_budget_s: float = 2.5
    state_probe_limit: int = 60       # how many elements get selected/toggle state in a snapshot
    search_max_nodes: int = 1500
    search_max_depth: int = 12
    scroll_scan_steps: int = 6
    scroll_scan_amount: int = -5
    annotate: bool = False            # save NNNN_annotated.png when capture_screenshots is True
    draw_cursor: bool = False         # draw the mouse pointer into captured screenshots
    capture_screenshots: bool = False # capture before/after PNGs during steps (off by default for low latency)
    image_format: str = "png"
    continue_on_error: bool = False
    log_level: str = "INFO"
    names: dict[str, list[str]] = field(default_factory=dict)
    policy: Policy = field(default_factory=Policy)

    def __post_init__(self) -> None:
        self.dataset_root = Path(self.dataset_root)
        if self.observe not in {"full", "light", "none"}:
            raise ValueError("observe must be 'full', 'light' or 'none'")

    def labels(self, key: str) -> list[str]:
        """Return configured labels first, then the English defaults."""
        merged: list[str] = []
        for name in list(self.names.get(key, [])) + DEFAULT_NAMES.get(key, []):
            if name not in merged:
                merged.append(name)
        return merged

    @property
    def trace_root(self) -> Path:
        return self.dataset_root

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunnerConfig:
        known = {f.name for f in fields(cls)}
        normalized = dict(data)
        if "trace_root" in normalized and "dataset_root" not in normalized:
            normalized["dataset_root"] = normalized["trace_root"]
        kwargs = {k: v for k, v in normalized.items() if k in known and k != "policy"}
        policy_known = {f.name for f in fields(Policy)}
        policy = Policy(**{k: v for k, v in dict(data.get("policy", {})).items() if k in policy_known})
        return cls(policy=policy, **kwargs)

    @classmethod
    def from_json(cls, path: str | Path) -> RunnerConfig:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["dataset_root"] = str(self.dataset_root)
        return data
