"""App adapters. Importing this package registers the built-in ones."""

from __future__ import annotations

from typing import Any, List, Set  # noqa: F401, UP035

from ..errors import UnknownAppError
from .base import AppAdapter, register_app, registered_apps  # noqa: F401
from .generic import PRESETS, GenericApp
from .settings import SettingsApp  # noqa: F401 (registers Settings and its actions)


def app_names() -> set[str]:
    return set(registered_apps()) | set(PRESETS)


def create_app(spec: Any) -> AppAdapter:
    """Create an adapter by name, preset, inline profile, or existing adapter."""
    if isinstance(spec, AppAdapter):
        return spec
    if isinstance(spec, dict):
        attributes = dict(spec)
        base = str(attributes.pop("base", "") or "").casefold()
        if base:
            registered = registered_apps()
            if base in registered:
                return registered[base](**attributes)
            if base not in PRESETS:
                raise UnknownAppError(f"Unknown app profile base {base!r}. Known: {', '.join(sorted(app_names()))}")
            template = dict(PRESETS[base])
            template.update(attributes)
            attributes = template
        if "name" not in attributes:
            attributes["name"] = str(attributes.get("display_name", "custom")).casefold().replace(" ", "_")
        attributes.setdefault("display_name", attributes["name"])
        return GenericApp(**attributes)
    key = str(spec).casefold()
    adapters = registered_apps()
    if key in adapters:
        return adapters[key]()
    if key in PRESETS:
        return GenericApp(**PRESETS[key])
    raise UnknownAppError(f"Unknown app {spec!r}. Known: {', '.join(sorted(app_names()))}")


def list_apps() -> list[str]:
    return sorted(app_names())
