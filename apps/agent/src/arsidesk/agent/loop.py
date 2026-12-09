"""LangGraph agent orchestrator for ArsiDesk.

Implements the observe -> plan -> classify -> policy -> (approval / execute / stop)
-> verify -> trace loop defined in docs/architecture.md.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import (
    AgentState,
    PolicyDecision,
    ProposedAction,
    RiskAssessment,
    VerificationResult,
)
from arsidesk.classifier.predict import classify_action
from arsidesk.executor.executor import ActionExecutor
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.policy.rejection import RejectionStore
from arsidesk.trace.recorder import build_trace_event
from arsidesk.verify.checker import verify_execution

try:
    from langgraph.graph import END, StateGraph

    _HAS_LANGGRAPH = True
except ImportError:  # pragma: no cover - fallback when langgraph is not installed
    END = "__end__"
    StateGraph = None
    _HAS_LANGGRAPH = False


ApprovalCallback = Callable[[ProposedAction, PolicyDecision], bool]


class ArsiDeskGraph:
    """Encapsulates the LangGraph nodes and routing for ArsiDesk task execution."""

    def __init__(
        self,
        *,
        planner: TaskPlanner,
        executor: ActionExecutor,
        policy_engine: Optional[PolicyEngine] = None,
        approval_callback: Optional[ApprovalCallback] = None,
    ) -> None:
        self.planner = planner
        self.executor = executor
        self.policy_engine = policy_engine or PolicyEngine()
        self.approval_callback = approval_callback

    def observe_node(self, state: AgentState) -> Dict[str, Any]:
        app = None
        if state.get("proposed_action"):
            app = state["proposed_action"].get("app")
        obs = self.executor.observe(app=app, light=False)
        payload = obs.get("structuredContent", obs) if isinstance(obs, dict) else {}
        return {
            "observation": payload.get("current_state", payload),
            "observation_id": payload.get("observation_id"),
            "iteration": state.get("iteration", 0) + 1,
        }

    def plan_node(self, state: AgentState) -> Dict[str, Any]:
        action = self.planner.propose_next_action(
            instruction=state["instruction"],
            observation=state.get("observation", {}),
            plan=state.get("plan", []),
            trace_events=state.get("trace_events", []),
        )
        return {
            "proposed_action": action.model_dump(),
            "status": "completed" if action.done else "planned",
        }

    def classify_node(self, state: AgentState) -> Dict[str, Any]:
        action = ProposedAction.model_validate(state["proposed_action"])
        risk = classify_action(action)
        return {"risk": risk.model_dump()}

    def policy_node(self, state: AgentState) -> Dict[str, Any]:
        action = ProposedAction.model_validate(state["proposed_action"])
        risk = RiskAssessment.model_validate(state["risk"])
        rejections = RejectionStore(state.get("rejected_signatures", []))
        engine = self.policy_engine
        if state.get("authorized_scope") and not engine.config.authorized_scope:
            engine = PolicyEngine(PolicyConfig(
                allow_replace_delete=engine.config.allow_replace_delete,
                require_approval_for_edit=engine.config.require_approval_for_edit,
                authorized_scope=list(state["authorized_scope"]),
            ))
        decision = engine.evaluate(action, risk, rejections=rejections)
        return {"policy_decision": decision.model_dump()}

    def approval_node(self, state: AgentState) -> Dict[str, Any]:
        action = ProposedAction.model_validate(state["proposed_action"])
        decision = PolicyDecision.model_validate(state["policy_decision"])
        approved = self.approval_callback(action, decision) if self.approval_callback else False
        rejected = list(state.get("rejected_signatures", []))
        if not approved:
            store = RejectionStore(rejected)
            store.record_rejection(action)
            rejected = store.signatures()
            new_decision = PolicyDecision(
                decision="deny",
                reason="Rejected by user.",
                approval_prompt=decision.approval_prompt,
            )
            return {
                "approval_response": False,
                "rejected_signatures": rejected,
                "policy_decision": new_decision.model_dump(),
                "status": "rejected",
            }
        approved_decision = PolicyDecision(
            decision="allow",
            reason="Approved by user.",
            approval_prompt=decision.approval_prompt,
        )
        return {
            "approval_response": True,
            "policy_decision": approved_decision.model_dump(),
        }

    def execute_node(self, state: AgentState) -> Dict[str, Any]:
        action = ProposedAction.model_validate(state["proposed_action"])
        decision = PolicyDecision.model_validate(state["policy_decision"])
        result = self.executor.execute(
            action,
            decision,
            expected_observation_id=state.get("observation_id"),
        )
        return {"execution_result": result}

    def verify_node(self, state: AgentState) -> Dict[str, Any]:
        action = ProposedAction.model_validate(state["proposed_action"])
        verification = verify_execution(action, state.get("execution_result") or {})
        return {"verification": verification.model_dump()}

    def stop_node(self, state: AgentState) -> Dict[str, Any]:
        decision = state.get("policy_decision") or {}
        return {
            "status": "stopped",
            "error": decision.get("reason", "Action stopped by policy."),
            "verification": VerificationResult(
                verified=False,
                details=decision.get("reason", "Action denied or rejected."),
                needs_replan=False,
            ).model_dump(),
        }

    def trace_node(self, state: AgentState) -> Dict[str, Any]:
        events = list(state.get("trace_events", []))
        events.append(build_trace_event(
            task_id=state.get("task_id", "task"),
            step=state.get("iteration", 1),
            action=state.get("proposed_action") or {},
            risk=state.get("risk") or {},
            policy_decision=state.get("policy_decision") or {},
            verification=state.get("verification"),
        ))
        return {"trace_events": events}

    @staticmethod
    def route_after_plan(state: AgentState) -> str:
        action = state.get("proposed_action") or {}
        if action.get("done"):
            return "done"
        return "classify"

    @staticmethod
    def route_after_policy(state: AgentState) -> str:
        decision = (state.get("policy_decision") or {}).get("decision", "deny")
        if decision == "allow":
            return "execute"
        if decision == "require_approval":
            return "approval"
        return "stop"

    @staticmethod
    def route_after_approval(state: AgentState) -> str:
        return "execute" if state.get("approval_response") else "stop"

    @staticmethod
    def route_after_trace(state: AgentState) -> str:
        if state.get("status") in {"completed", "stopped", "rejected"}:
            return END
        if state.get("iteration", 0) >= state.get("max_iterations", 10):
            return END
        return "observe"

    def compile(self) -> Any:
        """Build and compile the LangGraph StateGraph when langgraph is installed."""
        if not _HAS_LANGGRAPH or StateGraph is None:
            return self
        graph = StateGraph(AgentState)
        graph.add_node("observe", self.observe_node)
        graph.add_node("plan", self.plan_node)
        graph.add_node("classify", self.classify_node)
        graph.add_node("policy", self.policy_node)
        graph.add_node("approval", self.approval_node)
        graph.add_node("execute", self.execute_node)
        graph.add_node("verify", self.verify_node)
        graph.add_node("stop", self.stop_node)
        graph.add_node("trace", self.trace_node)

        graph.set_entry_point("observe")
        graph.add_edge("observe", "plan")
        graph.add_conditional_edges("plan", self.route_after_plan, {"done": END, "classify": "classify"})
        graph.add_edge("classify", "policy")
        graph.add_conditional_edges(
            "policy",
            self.route_after_policy,
            {"execute": "execute", "approval": "approval", "stop": "stop"},
        )
        graph.add_conditional_edges(
            "approval",
            self.route_after_approval,
            {"execute": "execute", "stop": "stop"},
        )
        graph.add_edge("execute", "verify")
        graph.add_edge("verify", "trace")
        graph.add_edge("stop", "trace")
        graph.add_conditional_edges("trace", self.route_after_trace, {"observe": "observe", END: END})
        return graph.compile()

    def invoke(self, initial_state: AgentState) -> AgentState:
        """Run the compiled LangGraph or the equivalent local state-machine fallback."""
        if _HAS_LANGGRAPH:
            return self.compile().invoke(initial_state)

        state: AgentState = dict(initial_state)  # type: ignore[assignment]
        state.setdefault("trace_events", [])
        state.setdefault("rejected_signatures", [])
        state.setdefault("iteration", 0)
        state.setdefault("max_iterations", 10)

        while True:
            state.update(self.observe_node(state))
            state.update(self.plan_node(state))
            if self.route_after_plan(state) == "done":
                break
            state.update(self.classify_node(state))
            state.update(self.policy_node(state))
            branch = self.route_after_policy(state)
            if branch == "approval":
                state.update(self.approval_node(state))
                branch = self.route_after_approval(state)
            if branch == "execute":
                state.update(self.execute_node(state))
                state.update(self.verify_node(state))
            else:
                state.update(self.stop_node(state))
            state.update(self.trace_node(state))
            if self.route_after_trace(state) == END:
                break
        return state
