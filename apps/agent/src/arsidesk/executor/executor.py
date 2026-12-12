"""Action executor: runs only actions authorized by the PolicyEngine."""

from __future__ import annotations

from typing import Any

from arsidesk.agent.schemas import PolicyDecision, ProposedAction
from arsidesk.executor.tool_router import ToolRouter


class ActionExecutor:
    """Executes authorized actions via ToolRouter."""

    def __init__(self, router: ToolRouter | None = None) -> None:
        self.router = router or ToolRouter()

    def describe(self) -> dict[str, Any]:
        return self.router.describe()

    def observe(
        self,
        *,
        app: str | None = None,
        light: bool = False,
        include_screenshot: bool = False,
    ) -> dict[str, Any]:
        return self.router.observe(app=app, light=light, include_screenshot=include_screenshot)

    def execute(
        self,
        action: ProposedAction,
        decision: PolicyDecision,
        *,
        expected_observation_id: str | None = None,
    ) -> dict[str, Any]:
        if decision.decision != "allow":
            raise PermissionError(
                f"Cannot execute action {action.operation!r} with policy decision {decision.decision!r}."
            )
        return self.router.execute_action(
            action,
            expected_observation_id=expected_observation_id,
        )
