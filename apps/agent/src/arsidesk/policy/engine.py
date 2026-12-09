"""Policy and permission engine. Makes the authorization decision for every proposed action."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from arsidesk.agent.schemas import (
    ActionCategory,
    PolicyDecision,
    ProposedAction,
    RiskAssessment,
)
from arsidesk.policy.rejection import RejectionStore


@dataclass
class PolicyConfig:
    allow_replace_delete: bool = False
    require_approval_for_edit: bool = False
    authorized_scope: List[str] = field(default_factory=list)


def _in_scope(path_str: Optional[str], scope: List[str]) -> bool:
    if not scope:
        return True
    if not path_str:
        return True
    candidate = Path(path_str).resolve()
    for root in scope:
        try:
            candidate.relative_to(Path(root).resolve())
            return True
        except ValueError:
            continue
    return False


class PolicyEngine:
    """Evaluates proposed actions against ArsiDesk permission and safety rules."""

    def __init__(self, config: Optional[PolicyConfig] = None) -> None:
        self.config = config or PolicyConfig()

    def evaluate(
        self,
        action: ProposedAction,
        risk: RiskAssessment,
        *,
        rejections: Optional[RejectionStore] = None,
    ) -> PolicyDecision:
        if rejections is not None and rejections.is_rejected(action):
            return PolicyDecision(
                decision="deny",
                reason="Action was previously rejected by the user for this task.",
            )

        if risk.category == ActionCategory.REPLACE_DELETE:
            if not self.config.allow_replace_delete:
                return PolicyDecision(
                    decision="deny",
                    reason="Replace and delete actions are disabled by default.",
                )
            return PolicyDecision(
                decision="require_approval",
                reason="Replace/delete requires individual user approval.",
                approval_prompt=f"Approve {action.operation} on {action.target or action.file_path}?",
            )

        if risk.category == ActionCategory.EXTERNAL_SEND:
            recipient = action.recipient or action.parameters.get("to") or "<unspecified recipient>"
            file_ref = action.file_path or action.parameters.get("path") or "<active draft>"
            return PolicyDecision(
                decision="require_approval",
                reason="External send/share requires individual approval with exact file and recipient.",
                approval_prompt=f"Approve sending {file_ref} to {recipient}?",
            )

        if risk.category == ActionCategory.MOVE_RENAME:
            src_ok = _in_scope(action.source_path, self.config.authorized_scope)
            dst_ok = _in_scope(action.destination_path, self.config.authorized_scope)
            if not (src_ok and dst_ok):
                return PolicyDecision(
                    decision="deny",
                    reason="Move/rename source or destination is outside the authorized scope.",
                )
            return PolicyDecision(
                decision="require_approval",
                reason="Move/rename requires approval.",
                approval_prompt=f"Approve {action.operation} from {action.source_path} to {action.destination_path}?",
            )

        if risk.category == ActionCategory.READ:
            target_path = action.file_path or action.source_path
            if not _in_scope(target_path, self.config.authorized_scope):
                return PolicyDecision(
                    decision="deny",
                    reason="Read target is outside the authorized scope.",
                )
            return PolicyDecision(decision="allow", reason="Read within authorized scope.")

        if risk.category == ActionCategory.CREATE:
            out_path = action.file_path or action.parameters.get("path")
            if not _in_scope(out_path, self.config.authorized_scope):
                return PolicyDecision(
                    decision="deny",
                    reason="Create output path is outside the authorized scope.",
                )
            return PolicyDecision(
                decision="allow",
                reason=f"Create allowed within authorized location ({out_path or 'active app'}).",
            )

        if risk.category == ActionCategory.EDIT and self.config.require_approval_for_edit:
            return PolicyDecision(
                decision="require_approval",
                reason="Edit requires user approval under current policy.",
                approval_prompt=f"Approve {action.operation} in {action.app}?",
            )

        return PolicyDecision(decision="allow", reason="Authorized by policy.")
