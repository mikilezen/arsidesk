"""Exception hierarchy. Every error raised on purpose derives from AutomationError."""

from __future__ import annotations

from typing import Any


class AutomationError(Exception):
    """Base class. ``hint`` tells the operator what to try next."""

    retryable = False

    def __init__(self, message: str = "", *, hint: str = "", **details: Any):
        super().__init__(message)
        self.hint = hint
        self.details = details

    def __str__(self) -> str:
        text = super().__str__()
        return f"{text}  [hint: {self.hint}]" if self.hint else text


class PlatformError(AutomationError):
    """The operating system cannot do what was asked (for example, not Windows)."""


class DependencyError(AutomationError):
    """A required third-party package is missing."""


class TaskValidationError(AutomationError):
    """A task file is malformed. Raised before anything touches the screen."""


class UnknownActionError(TaskValidationError):
    """The task uses an action type nobody registered."""


class UnknownAppError(TaskValidationError):
    """The task names an app that has no adapter."""


class PolicyViolation(AutomationError):
    """The action would break the active safety policy (hotkeys, clipboard, COM writes...)."""


class WindowNotFound(AutomationError):
    """No window matched the app's window spec in time."""

    retryable = True


class TargetNotFound(AutomationError):
    """No visible UI element matched the query in time."""

    retryable = True


class VerificationFailed(AutomationError):
    """The expected result of an action did not show up on screen."""

    retryable = True


class ActionFailed(AutomationError):
    """An action failed for a reason that is not covered by a more specific error."""


class StopRequested(AutomationError):
    """The operator cancelled the active task runtime."""


class SecureDesktopError(AutomationError):
    """Windows is showing a secure desktop (UAC prompt, lock screen). UI Automation cannot see it."""


def is_fatal(exc: BaseException) -> bool:
    """Errors that must never be swallowed by optional/on_fail/try handling."""
    return isinstance(exc, (KeyboardInterrupt, SystemExit, PolicyViolation, StopRequested)) or type(exc).__name__ == "FailSafeException"
