"""LangGraph agent orchestrator for ArsiDesk.

Implements the observe -> plan -> classify -> policy -> (approval / execute / stop)
-> verify -> trace loop defined in docs/architecture.md.
"""

from __future__ import annotations


import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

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
StepCallback = Callable[[str, dict[str, Any]], None]
logger = logging.getLogger(__name__)


class ArsiDeskGraph:
    """Encapsulates the LangGraph nodes and routing for ArsiDesk task execution."""

    def __init__(
        self,
        *,
        planner: TaskPlanner,
        executor: ActionExecutor,
        policy_engine: PolicyEngine | None = None,
        approval_callback: ApprovalCallback | None = None,
        on_step: StepCallback | None = None,
        pause_check: Callable[[], None] | None = None,
        observe_timeout: float | None = 15.0,
        enable_vision_fallback: bool = False,
        enable_tool_discovery: bool = False,
    ) -> None:
        self.planner = planner
        self.executor = executor
        self.policy_engine = policy_engine or PolicyEngine()
        self.approval_callback = approval_callback
        self.on_step = on_step
        self.pause_check = pause_check
        self.observe_timeout = observe_timeout
        self.enable_vision_fallback = enable_vision_fallback
        self.enable_tool_discovery = enable_tool_discovery

    def _emit_step(self, label: str, payload: dict[str, Any] | None = None) -> None:
        if self.pause_check is not None:
            self.pause_check()
        if self.on_step is not None:
            try:
                self.on_step(label, payload or {})
            except Exception:
                logger.debug("on_step callback raised", exc_info=True)

    def _observe_with_timeout(
        self,
        *,
        app: str | None,
        light: bool,
        include_screenshot: bool = False,
    ) -> dict[str, Any]:
        if self.observe_timeout is None or self.observe_timeout <= 0:
            return self.executor.observe(app=app, light=light, include_screenshot=include_screenshot)
        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(
            self.executor.observe,
            app=app,
            light=light,
            include_screenshot=include_screenshot,
        )
        try:
            return future.result(timeout=self.observe_timeout)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def observe_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 0) + 1
        app = None
        if state.get("proposed_action"):
            app = state["proposed_action"].get("app")
        self._emit_step(f"Observing {app or 'desktop'}...")
        logger.info("[step %d] observe (app=%s, light=False)", step, app or "active")
        try:
            obs = self._observe_with_timeout(app=app, light=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[step %d] full observe failed/timed out (%s); falling back to light=True",
                step,
                exc,
            )
            try:
                obs = self._observe_with_timeout(app=app, light=True)
            except Exception as light_exc:  # noqa: BLE001
                logger.warning(
                    "[step %d] light observe also failed (%s); continuing with empty observation",
                    step,
                    light_exc,
                )
                obs = {"structuredContent": {"current_state": {"ui": {"error": "observe_timeout", "detail": str(light_exc)}}}}
        payload = obs.get("structuredContent", obs) if isinstance(obs, dict) else {}
        if isinstance(obs, dict) and obs.get("isError") and app is not None:
            logger.info("[step %d] observe(app=%s) returned error; falling back to desktop observe(app=None)", step, app)
            try:
                fallback_obs = self._observe_with_timeout(app=None, light=True)
                fallback_payload = fallback_obs.get("structuredContent", fallback_obs) if isinstance(fallback_obs, dict) else {}
                if isinstance(fallback_payload, dict) and "current_state" in fallback_payload:
                    payload = fallback_payload
            except Exception:
                logger.debug("[step %d] fallback observe failed", step, exc_info=True)
        current_state = payload.get("current_state", payload)
        ui_block = current_state.get("ui", {}) if isinstance(current_state, dict) else {}
        if (
            self.enable_vision_fallback
            and isinstance(ui_block, dict)
            and not ui_block.get("elements")
            and (ui_block.get("truncated") or ui_block.get("error"))
        ):
            logger.info("[step %d] UIA tree empty/truncated; requesting screenshot fallback", step)
            try:
                vis_obs = self._observe_with_timeout(app=app, light=True, include_screenshot=True)
                vis_payload = vis_obs.get("structuredContent", vis_obs) if isinstance(vis_obs, dict) else {}
                if isinstance(vis_payload, dict) and "current_state" in vis_payload:
                    payload = vis_payload
                    current_state = payload.get("current_state", payload)
            except Exception:
                logger.debug("[step %d] vision fallback failed", step, exc_info=True)

        result: dict[str, Any] = {
            "observation": current_state,
            "observation_id": payload.get("observation_id"),
            "iteration": step,
        }
        ui_summary = current_state.get("ui", {}) if isinstance(current_state, dict) else {}
        if isinstance(ui_summary, dict):
            win = ui_summary.get("window") or {}
            foc = ui_summary.get("focused") or {}
            open_wins = ui_summary.get("open_windows") or []
            elems = ui_summary.get("elements") or []
            logger.info(
                "[step %d] observed: window=%r state=%s focused=%r elements=%d open_windows=%d%s",
                step,
                win.get("name"),
                win.get("state"),
                foc.get("name"),
                len(elems) if isinstance(elems, list) else 0,
                len(open_wins) if isinstance(open_wins, list) else 0,
                f" error={ui_summary.get('error')}" if ui_summary.get("error") else "",
            )
        if (
            self.enable_tool_discovery
            and not state.get("available_actions")
            and hasattr(self.executor, "describe")
        ):
            try:
                desc = self.executor.describe()
                desc_payload = desc.get("structuredContent", desc) if isinstance(desc, dict) else {}
                actions = desc_payload.get("actions") if isinstance(desc_payload, dict) else None
                if isinstance(actions, list):
                    result["available_actions"] = [
                        {
                            "name": a.get("name"),
                            "required": a.get("required", []),
                            "optional": a.get("optional", []),
                        }
                        for a in actions
                        if isinstance(a, dict) and a.get("name")
                    ]
            except Exception:
                logger.debug("[step %d] tool discovery failed", step, exc_info=True)
        return result

    def plan_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        self._emit_step("Planning next action...")
        logger.info("[step %d] plan (proposing next action)", step)
        action = self.planner.propose_next_action(
            instruction=state["instruction"],
            observation=state.get("observation", {}),
            plan=state.get("plan", []),
            trace_events=state.get("trace_events", []),
            available_actions=state.get("available_actions"),
            short_term_memory=state.get("short_term_memory", ""),
        )
        if action.operation.casefold() == "open_app" and not action.done:
            def _extract_app_name(act_dict: dict[str, Any]) -> str:
                params = act_dict.get("parameters") or {}
                target_val = act_dict.get("target")
                target_str = (
                    target_val.get("name", "")
                    if isinstance(target_val, dict)
                    else str(target_val or "")
                )
                return str(
                    params.get("app")
                    or params.get("app_name")
                    or params.get("name")
                    or target_str
                    or act_dict.get("app")
                    or ""
                ).strip().casefold()

            opened_apps = {
                _extract_app_name(ev.get("action") or {})
                for ev in state.get("trace_events", [])
                if (ev.get("action") or {}).get("operation", "").casefold() == "open_app"
                and (ev.get("verification") or {}).get("verified")
            }
            target_app = _extract_app_name(action.model_dump())
            if target_app and target_app in opened_apps:
                logger.info(
                    "[step %d] %s already opened and verified in this task; completing checkpoint",
                    step,
                    target_app,
                )
                action = ProposedAction(
                    app=action.app,
                    operation="checkpoint",
                    reason=f"{target_app} is already open and verified.",
                    expected_outcome=action.expected_outcome or f"{target_app} is open.",
                    done=True,
                )
        logger.info(
            "[step %d] plan -> %s.%s (done=%s) target=%r params=%r",
            step,
            action.app,
            action.operation,
            action.done,
            action.target,
            action.parameters,
        )
        if action.thought:
            logger.info("[step %d] thought: %s", step, action.thought)
        if action.reason:
            logger.info("[step %d] reason: %s", step, action.reason)
        return {
            "proposed_action": action.model_dump(),
            "status": "completed" if action.done else "planned",
        }

    def classify_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        action = ProposedAction.model_validate(state["proposed_action"])
        self._emit_step(f"Classifying {action.app}.{action.operation}...")
        risk = classify_action(action)
        logger.info(
            "[step %d] classify -> category=%s risk=%.2f",
            step,
            risk.category.value,
            risk.risk_score,
        )
        return {"risk": risk.model_dump()}

    def policy_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        action = ProposedAction.model_validate(state["proposed_action"])
        self._emit_step(f"Checking policy for {action.app}.{action.operation}...")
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
        logger.info("[step %d] policy -> %s (%s)", step, decision.decision, decision.reason)
        return {"policy_decision": decision.model_dump()}

    def approval_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        action = ProposedAction.model_validate(state["proposed_action"])
        decision = PolicyDecision.model_validate(state["policy_decision"])
        approved = self.approval_callback(action, decision) if self.approval_callback else False
        logger.info("[step %d] approval -> approved=%s", step, approved)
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

    def execute_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        action = ProposedAction.model_validate(state["proposed_action"])
        decision = PolicyDecision.model_validate(state["policy_decision"])
        self._emit_step(f"Executing {action.app}.{action.operation}...")
        logger.info("[step %d] execute -> %s.%s", step, action.app, action.operation)
        result = self.executor.execute(
            action,
            decision,
            expected_observation_id=state.get("observation_id"),
        )
        return {"execution_result": result}

    def verify_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        action = ProposedAction.model_validate(state["proposed_action"])
        self._emit_step(f"Verifying {action.app}.{action.operation}...")
        verification = verify_execution(
            action,
            state.get("execution_result") or {},
            pre_observation_id=state.get("observation_id"),
            pre_observation=state.get("observation"),
        )
        logger.info("[step %d] verify -> verified=%s (%s)", step, verification.verified, verification.details)
        update: dict[str, Any] = {"verification": verification.model_dump()}
        if state.get("status") == "completed" and not verification.verified:
            update["status"] = "planned"
        return update

    def stop_node(self, state: AgentState) -> dict[str, Any]:
        step = state.get("iteration", 1)
        decision = state.get("policy_decision") or {}
        reason = decision.get("reason", "Action stopped by policy.")
        logger.info("[step %d] stop -> %s", step, reason)
        return {
            "status": "stopped",
            "error": reason,
            "verification": VerificationResult(
                verified=False,
                details=decision.get("reason", "Action denied or rejected."),
                needs_replan=False,
            ).model_dump(),
        }

    def trace_node(self, state: AgentState) -> dict[str, Any]:
        events = list(state.get("trace_events", []))
        events.append(build_trace_event(
            task_id=state.get("task_id", "task"),
            step=state.get("iteration", 1),
            action=state.get("proposed_action") or {},
            risk=state.get("risk") or {},
            policy_decision=state.get("policy_decision") or {},
            verification=state.get("verification"),
        ))
        self._emit_step("Recording trace...", {"trace_events": events})
        return {"trace_events": events}

    @staticmethod
    def route_after_plan(state: AgentState) -> str:
        action = state.get("proposed_action") or {}
        if action.get("done") and str(action.get("operation", "checkpoint")).casefold() == "checkpoint":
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
