"""Generic adapter: drives *any* window from the name/role/pixel targets alone.

Use it three ways:

* ``"app": "generic"``      the window that is in front right now,
* ``"app": "notepad"``      one of the presets below (best effort; confirm names with --dump-ui),
* ``"app": {"name": "x", "window_spec": {"class_names": [...], "title_regex": "..."}, "search_term": "X"}``
  an inline spec inside the task file, no Python needed.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..uia import WindowSpec
from .base import AppAdapter, register_app


@register_app
class GenericApp(AppAdapter):
    name = "generic"
    display_name = "the current window"

    def find_window(self, runner: Any) -> Optional[Any]:
        if self.window_spec.is_empty():
            return runner.uia.foreground_window()
        return super().find_window(runner)


def _spec(*classes: str, title: str = "") -> WindowSpec:
    return WindowSpec(class_names=tuple(classes), title_regex=title)


#: Window specs are best effort and depend on the Windows build. ``--dump-ui <app>`` shows the truth.
PRESETS: Dict[str, Dict[str, Any]] = {
    "notepad": dict(name="notepad", display_name="Notepad", window_spec=_spec("Notepad"),
                    search_term="Notepad", launch_command=["notepad.exe"]),
    "calculator": dict(name="calculator", display_name="Calculator",
                       window_spec=_spec("ApplicationFrameWindow", title=r"^Calculator$"),
                       search_term="Calculator", launch_uri="calculator:"),
    "explorer": dict(name="explorer", display_name="File Explorer", window_spec=_spec("CabinetWClass"),
                     search_term="File Explorer", launch_command=["explorer.exe"]),
    "paint": dict(name="paint", display_name="Paint", window_spec=_spec("MSPaintApp"),
                  search_term="Paint", launch_command=["mspaint.exe"]),
    "powerpoint": dict(name="powerpoint", display_name="PowerPoint", window_spec=_spec("PPTFrameClass"),
                 search_term="PowerPoint", launch_command=["powerpnt.exe"]),
    "word": dict(name="word", display_name="Word", window_spec=_spec("OpusApp"),
                 search_term="Word", launch_command=["winword.exe"]),
    "excel": dict(name="excel", display_name="Excel", window_spec=_spec("XLMAIN"),
                  search_term="Excel", launch_command=["excel.exe"]),
    "outlook": dict(name="outlook", display_name="Outlook",
                    window_spec=_spec("rctrl_renwnd32", "Olk", title=r"Outlook"),
                    search_term="Outlook", launch_command=["outlook.exe"]),
    "vscode": dict(name="vscode", display_name="Visual Studio Code",
                   window_spec=_spec(title=r"Visual Studio Code$"),
                   search_term="Visual Studio Code", launch_command=["code.exe"]),
    "telegram": dict(name="telegram", display_name="Telegram",
                     # Telegram uses the active chat name as its window title on this machine.
                     # Match the observed top-level window class instead of requiring "Telegram" in the title.
                     window_spec=_spec("class MainWindow"),
                     search_term="Telegram", result_names=("Telegram", "Telegram Desktop")),
    "edge": dict(name="edge", display_name="Microsoft Edge", window_spec=_spec("Chrome_WidgetWin_1", title=r"Edge$"),
                 search_term="Microsoft Edge", launch_command=["msedge.exe"]),
    "chrome": dict(name="chrome", display_name="Google Chrome",
                   window_spec=_spec("Chrome_WidgetWin_1", title=r"Google Chrome$"),
                   search_term="Google Chrome", launch_command=["chrome.exe"]),
    "task_manager": dict(name="task_manager", display_name="Task Manager", window_spec=_spec("TaskManagerWindow"),
                         search_term="Task Manager", launch_command=["taskmgr.exe"]),
}
