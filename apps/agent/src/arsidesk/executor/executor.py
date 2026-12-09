"""Action executor: runs only actions authorized by the PolicyEngine."""

from __future__ import annotations

from typing import Any, Dict, Optional

from arsidesk.agent.schemas import PolicyDecision, ProposedAction
from arsidesk.executor.tool_router import ToolRouter


class ActionExecutor:
    """Executes authorized actions via ToolRouter."""

    def __init__(self, router: Optional[ToolRouter] = None) -> None:
        self.router = router or ToolRouter()

    def describe(self) -> Dict[str, Any]:
        return self.router.describe()

    def observe(
        self,
        *,
        app: Optional[str] = None,
        light: bool = False,
        include_screenshot: bool = False,
    ) -> Dict[str, Any]:
        return self.router.observe(app=app, light=light, include_screenshot=include_screenshot)

    def execute(
        self,
        action: ProposedAction,
        decision: PolicyDecision,
        *,
        expected_observation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if decision.decision != "allow":
            raise PermissionError(
                f"Cannot execute action {action.operation!r} with policy decision {decision.decision!r}."
            )
        return self.router.execute_action(
            action,
            expected_observation_id=expected_observation_id,
        )
