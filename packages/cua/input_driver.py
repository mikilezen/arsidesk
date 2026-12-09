"""Input facade that applies policy and exposes the trace recorder's input contract."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .errors import DependencyError
from .human_input import HumanInput


class InputDriver:
    def __init__(self, typing_interval: float = 0.035, human_input_cls: Any = None, policy: Any = None,
                 stop_check: Any = None):
        self.policy = policy
        driver_class = human_input_cls or HumanInput
        try:
            if human_input_cls is None:
                self.driver = driver_class(typing_interval=typing_interval, stop_check=stop_check)
            else:
                self.driver = driver_class(typing_interval=typing_interval)
        except RuntimeError as exc:
            if "pyautogui" in str(exc).casefold():
                raise DependencyError(str(exc), hint="Install the project's requirements.txt in its virtual environment.") from exc
            raise
        self.notes: List[str] = []
        self.stop_check = stop_check
        self.backend_name = "visible mouse + per-character keyboard (PyAutoGUI/Win32)"

    @property
    def last_move_path(self) -> List[Dict[str, Any]]:
        return self.driver.last_move_path

    @property
    def last_pointer_events(self) -> List[Dict[str, Any]]:
        return self.driver.last_pointer_events

    @property
    def last_input_events(self) -> List[Dict[str, Any]]:
        return self.driver.last_input_events

    def reset_logs(self) -> None:
        self.driver.last_move_path.clear()
        self.driver.last_pointer_events.clear()
        self.driver.last_input_events.clear()

    def position(self) -> List[int]:
        point = self.driver._pyautogui.position()
        return [int(point.x), int(point.y)]

    def screenshot(self) -> Any:
        return self.driver._pyautogui.screenshot()

    def move_to(self, x: int, y: int, duration: Optional[float] = None) -> None:
        if self.stop_check is not None:
            self.stop_check()
        self.driver.move_to(x, y, duration=duration)

    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        if self.stop_check is not None:
            self.stop_check()
        self.driver.click(x, y, button=button, count=count)

    def drag(self, start: Any, end: Any, duration: float = 0.5) -> None:
        self.driver.drag(tuple(start), tuple(end), duration=duration)

    def scroll(self, amount: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        self.driver.scroll(amount, x, y)

    def type_text(self, text: str) -> None:
        if self.stop_check is not None:
            self.stop_check()
        self.driver.type_text(str(text))

    def check_key(self, key: str) -> None:
        """Keyboard shortcuts are allowed; only known policy fallback launches are blocked elsewhere."""
        return None

    def press(self, key: str) -> None:
        if self.stop_check is not None:
            self.stop_check()
        self.check_key(key)
        normalized = str(key).strip()
        if any(char in normalized for char in "+,"):
            keys = [part.strip() for part in normalized.replace(",", "+").split("+") if part.strip()]
            self.driver._pyautogui.hotkey(*keys)
            self.driver.last_input_events.append({"type": "hotkey", "keys": keys})
            return
        self.driver.press(normalized)
