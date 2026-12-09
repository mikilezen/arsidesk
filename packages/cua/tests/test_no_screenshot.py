"""Verify ACIP _snapshot scrapes UI/document content without taking screenshots by default."""

from __future__ import annotations

import sys
from pathlib import Path

_PACKAGES_DIR = Path(__file__).resolve().parents[3]
if str(_PACKAGES_DIR) not in sys.path:
    sys.path.insert(0, str(_PACKAGES_DIR))

from cua.acip import _snapshot  # noqa: E402
from cua.apps import list_apps  # noqa: E402


class _FailOnScreenshotInput:
    def screenshot(self):
        raise AssertionError("screenshot() must not be called when include_screenshot=False")


class _FakeRunner:
    def __init__(self) -> None:
        self.input = _FailOnScreenshotInput()

    def observe_ui(self, light=None):
        return {"window": {"title": "Book1 - Excel"}, "elements": []}

    def observe_document(self):
        return {"app": "excel", "active_sheet": "Sheet1"}


def test_snapshot_no_screenshot_by_default() -> None:
    snapshot, obs_id = _snapshot(_FakeRunner(), include_screenshot=False)
    assert "ui" in snapshot
    assert snapshot["document"]["active_sheet"] == "Sheet1"
    assert "screenshot" not in snapshot
    assert "visual_fingerprint" not in snapshot
    assert isinstance(obs_id, str) and len(obs_id) == 24


def test_office_presets_registered() -> None:
    apps = set(list_apps())
    for name in ("word", "excel", "powerpoint", "outlook", "explorer"):
        assert name in apps
