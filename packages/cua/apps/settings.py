"""Windows Settings (Windows 10 and 11).

Everything is done with the mouse and keyboard like a person would: open Settings from the Start
menu, click the left-hand category, click the page card, pick a tile. ``settings_goto`` strings
those clicks together and has a fallback ladder for every page:

    1. the page label is visible          -> click it
    2. it is below the fold               -> scroll with the mouse wheel, then click it
    3. layout differs (narrow window...)  -> click the "Find a setting" box, type the page name, click the result
    4. still nothing, and the policy allows non-human fallbacks -> ms-settings:<page> URI (flagged in the data)

Element names are matched case-insensitively and by "contains", because Settings often appends a
description to a card name ("Themes, Install, create, manage"). Add other languages to PAGE_LABELS.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from ..errors import TargetNotFound, TaskValidationError
from ..registry import register_action
from ..uia import WindowSpec
from .base import AppAdapter, register_app

#: page -> the labels it may carry on screen (first = preferred). Extend for other languages.
PAGE_LABELS: Dict[str, List[str]] = {
    "personalization": ["Personalization"],
    "themes": ["Themes"],
    "colors": ["Colors", "Colours"],
    "background": ["Background"],
    "lock screen": ["Lock screen"],
    "start": ["Start"],
    "taskbar": ["Taskbar"],
    "fonts": ["Fonts"],
    "system": ["System"],
    "display": ["Display"],
    "sound": ["Sound"],
    "notifications": ["Notifications"],
    "bluetooth & devices": ["Bluetooth & devices", "Bluetooth and devices", "Devices"],
    "network & internet": ["Network & internet", "Network and internet"],
    "apps": ["Apps"],
    "accounts": ["Accounts"],
    "time & language": ["Time & language", "Time and language"],
    "gaming": ["Gaming"],
    "accessibility": ["Accessibility", "Ease of Access"],
    "privacy & security": ["Privacy & security", "Privacy"],
    "windows update": ["Windows Update", "Update & Security"],
}

#: Used only by the opt-in, non-human fallback (Policy.allow_nonhuman_fallbacks).
SETTINGS_URIS: Dict[str, str] = {
    "personalization": "ms-settings:personalization",
    "themes": "ms-settings:themes",
    "colors": "ms-settings:colors",
    "background": "ms-settings:personalization-background",
    "lock screen": "ms-settings:lockscreen",
    "start": "ms-settings:personalization-start",
    "taskbar": "ms-settings:taskbar",
    "fonts": "ms-settings:fonts",
    "system": "ms-settings:display",
    "display": "ms-settings:display",
    "sound": "ms-settings:sound",
    "notifications": "ms-settings:notifications",
    "bluetooth & devices": "ms-settings:bluetooth",
    "network & internet": "ms-settings:network",
    "apps": "ms-settings:appsfeatures",
    "accounts": "ms-settings:yourinfo",
    "time & language": "ms-settings:dateandtime",
    "gaming": "ms-settings:gaming-gamebar",
    "accessibility": "ms-settings:easeofaccess",
    "privacy & security": "ms-settings:privacy",
    "windows update": "ms-settings:windowsupdate",
}


def page_labels(page: str) -> List[str]:
    """Every label a page may have on screen, the name as written first."""
    key = str(page).strip().casefold()
    labels = [str(page).strip()]
    labels += [label for label in PAGE_LABELS.get(key, []) if label.casefold() != key]
    return labels


def split_path(path: Any) -> List[str]:
    """['Personalization', 'Themes'] or 'Personalization > Themes' -> list of page names."""
    parts = re.split(r">|»", path) if isinstance(path, str) else [str(item) for item in path]
    return [part.strip() for part in parts if str(part).strip()]


@register_app
class SettingsApp(AppAdapter):
    name = "settings"
    aliases = ("windows_settings", "ms-settings")
    display_name = "Settings"
    window_spec = WindowSpec(class_names=("ApplicationFrameWindow",), title_regex=r"^Settings$")
    search_term = "Settings"
    result_names = ("Settings",)
    launch_uri = "ms-settings:"


def _search_for_page(r: Any, page: str, labels: List[str]) -> bool:
    """Fallback 3: use the 'Find a setting' box exactly as a person would."""
    box = {"any_of": r.labels("settings_search"), "role": "edit"}
    if r.wait_for_target(box, timeout=3.0) is None:
        return False
    r.click(box, label="Click the Settings search box")
    r.type_text(page, tool="tool_settings_search", label=f"Search Settings for {page}")
    result = {"any_of": labels, "role": "listitem", "exclude_role": ["edit"]}
    if r.wait_for_target(result, timeout=5.0) is not None:
        r.click(result, label=f"Open the {page} search result")
    else:
        r.press_key("enter", label=f"Press Enter to open the first {page} result")
    return True


def _open_page(r: Any, page: str, depth: int, allow_search: bool) -> None:
    labels = page_labels(page)
    query: Dict[str, Any] = {"any_of": labels, "exclude_role": ["edit"]}
    if depth == 0:
        query["prefer"] = {"region": "left"}  # top-level categories live in the left navigation
    if r.wait_for_target(query, timeout=r.config.resolve_timeout) is not None or r.scroll_until_visible(query):
        r.click(query, label=f"Open {page} in Settings", scroll_to_find=True)
        return
    if allow_search and _search_for_page(r, page, labels):
        return
    uri = SETTINGS_URIS.get(page.casefold())
    if uri and r.policy.allow_nonhuman_fallbacks:
        r.launch_process(uri=uri, label=f"Open the {page} page directly (fallback)")
        return
    raise TargetNotFound(
        f"Could not open the Settings page {page!r}.",
        hint="Run --dump-ui settings to see the real names, add them to PAGE_LABELS, "
             "or allow --allow-fallback-launch.",
    )


@register_action(
    "settings_goto",
    required=("path",),
    optional=("search_fallback", "verify"),
    app="settings",
    description="Click through Settings pages, e.g. path ['Personalization', 'Themes'].",
)
def settings_goto(r: Any, a: Dict[str, Any]) -> None:
    pages = split_path(a["path"])
    if not pages:
        raise TaskValidationError("settings_goto.path is empty")
    r.use_app("settings")
    for depth, page in enumerate(pages):
        _open_page(r, page, depth, allow_search=bool(a.get("search_fallback", True)))
    if a.get("verify", True):
        r.poll({"exists": {"any_of": page_labels(pages[-1]), "role": "text"}}, timeout=3.0, soft=True,
               label=f"Arrival at {pages[-1]}")
