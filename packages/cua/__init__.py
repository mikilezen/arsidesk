"""ArsiDesk Computer Use: reusable, visible desktop actions and trace capture."""

from . import builtin_actions as _builtin_actions  # register common actions
from . import apps as _apps  # register app adapters and app-specific actions
from .config import Policy, RunnerConfig
from .plugin import ComputerUsePlugin, create_default_plugin, make_request
from .registry import list_actions, register_action, validate_task
from .runner import Runner

__all__ = [
    "ComputerUsePlugin", "Policy", "Runner", "RunnerConfig", "create_default_plugin",
    "list_actions", "make_request", "register_action", "validate_task",
]
