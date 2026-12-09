"""App adapters: everything that is specific to one application.

An adapter tells the runner how to *recognise* the app's window, how to *open* it, what its
*document state* looks like (for the observation), and may add *actions* of its own. The runner and
the built-in actions never mention a concrete app, which is what lets one engine drive PowerPoint,
Windows Settings, Notepad, Word... To add an app:

    from uiagent import AppAdapter, WindowSpec, register_app

    @register_app
    class MyApp(AppAdapter):
        name = "myapp"
        display_name = "My App"
        window_spec = WindowSpec(class_names=("MyAppWindow",))
        search_term = "My App"          # what a person would type into Start to open it
"""

from __future__ import annotations

import subprocess
import time
from typing import Any, Dict, Optional, Sequence, Tuple, Type

from .. import winapi
from ..errors import WindowNotFound
from ..geometry import box_valid
from ..uia import WindowSpec

_APPS: Dict[str, Type["AppAdapter"]] = {}


def register_app(cls: Type["AppAdapter"]) -> Type["AppAdapter"]:
    _APPS[cls.name.casefold()] = cls
    for alias in cls.aliases:
        _APPS[alias.casefold()] = cls
    return cls


def registered_apps() -> Dict[str, Type["AppAdapter"]]:
    return dict(_APPS)


class AppAdapter:
    name = "app"
    aliases: Tuple[str, ...] = ()
    display_name = "App"
    window_spec = WindowSpec()
    search_term = ""                       # typed into Start search by open_app
    result_names: Tuple[str, ...] = ()     # names of the Start result to click (default: search_term)
    launch_command: Optional[Sequence[str]] = None   # non-human fallback
    launch_uri: Optional[str] = None                 # non-human fallback
    auto_launch = False                    # launch at connect() when the window is missing

    def __init__(self, **overrides: Any):
        self.window: Any = None
        for key, value in overrides.items():
            if key == "window_spec":
                value = WindowSpec.from_any(value)
            setattr(self, key, value)

    # ----------------------------------------------------------- window access
    def find_window(self, runner: Any) -> Optional[Any]:
        """The app's top-level window (the one in front when there are several)."""
        windows = runner.uia.find_windows(self.window_spec)
        if not windows:
            return None
        foreground = runner.uia.foreground_window()
        if foreground is not None:
            for window in windows:
                if runner.uia.same(window, foreground):
                    return window
        return windows[0]

    def wait_for_window(self, runner: Any, timeout: float) -> Any:
        end = time.monotonic() + max(0.0, timeout)
        while True:
            window = self.find_window(runner)
            if window is not None:
                self.window = window
                return window
            if time.monotonic() >= end:
                break
            time.sleep(runner.config.poll_interval)
        raise WindowNotFound(
            f"{self.display_name} did not open within {timeout:.0f}s.",
            hint="Raise wait_timeout, or run --dump-ui to check the window class/title in this app's WindowSpec.",
        )

    def is_foreground(self, runner: Any) -> bool:
        foreground = runner.uia.foreground_window()
        if foreground is None or self.window_spec.is_empty():
            return foreground is not None
        return runner.uia.window_matches(foreground, self.window_spec)

    def focus(self, runner: Any, *, record: bool = True) -> None:
        """Bring the window forward. Ladder: restore if minimised -> ask Windows -> click the title bar."""
        window = self.window or self.find_window(runner)
        if window is None:
            raise WindowNotFound(f"No open window for {self.display_name}.")
        self.window = window
        if self.is_foreground(runner):
            return
        for _ in range(2):
            if runner.uia.window_state(window) == "minimized":
                try:
                    winapi.show_window(int(window.NativeWindowHandle))
                except Exception:
                    pass
            try:
                window.SetActive()
            except Exception:
                pass
            runner.sleep(0.4)
            if self.is_foreground(runner):
                return
        box = runner.uia.box(window)
        if box_valid(box):
            point = [round(box[0] + 0.6 * (box[2] - box[0])), box[1] + 12]
            if record:
                runner.click({"x": point[0], "y": point[1]},
                             label=f"Click the {self.display_name} title bar to bring it forward")
            else:
                runner.input.click(point[0], point[1])
            runner.sleep(0.4)
        if not self.is_foreground(runner):
            raise WindowNotFound(
                f"{self.display_name} is not in the foreground.",
                hint="Bring its window to the front, close blocking dialogs, and rerun the task.",
            )

    # -------------------------------------------------------------- lifecycle
    def connect(self, runner: Any) -> None:
        """Attach before recording starts. Never launches unless ``auto_launch`` is set."""
        window = self.find_window(runner)
        if window is None and self.auto_launch:
            window = self.launch_and_wait(runner)
        self.window = window
        if window is not None:
            self.focus(runner, record=False)

    def launch_and_wait(self, runner: Any) -> Any:
        if not self.launch_command:
            raise WindowNotFound(f"{self.display_name} is not open and has no launch command.")
        subprocess.Popen(list(self.launch_command), close_fds=True)
        return self.wait_for_window(runner, runner.config.wait_timeout)

    # ------------------------------------------------------------ observation
    def observe_document(self, runner: Any) -> Dict[str, Any]:
        """App-specific state stored under ``observation.document`` in every step."""
        window = self.window
        return {"app": self.name, "window_box": runner.uia.box(window) if window is not None else None}

    def resolve_special_target(self, runner: Any, query: Dict[str, Any]) -> Optional[Tuple[list, Any]]:
        """Resolve app-specific point targets (PowerPoint: placeholder / slide_point). None = not mine."""
        return None
