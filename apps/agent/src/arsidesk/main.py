"""Command-line entrypoint for running an ArsiDesk agent task."""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import sys
import uuid
from typing import List, Optional
from collections.abc import Sequence
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional when env vars are already set
    load_dotenv = None

from arsidesk.agent.loop import ArsiDeskGraph
from arsidesk.agent.planner import TaskPlanner
from arsidesk.agent.schemas import AgentState, PolicyDecision, ProposedAction
from arsidesk.executor.executor import ActionExecutor
from arsidesk.executor.tool_router import ToolRouter
from arsidesk.llm.router import LLMRouter
from arsidesk.memory.personal import PersonalMemory
from arsidesk.policy.engine import PolicyConfig, PolicyEngine
from arsidesk.storage.db import LocalStore
from arsidesk.trace.replay import replay_trace


def prompt_user_approval(action: ProposedAction, decision: PolicyDecision) -> bool:
    """Prompt the user in the terminal before executing an action requiring approval."""
    prompt_text = decision.approval_prompt or (
        f"Approve {action.app}.{action.operation} (target={action.target!r})?"
    )
    print(f"\n[APPROVAL REQUIRED] {prompt_text}")
    if action.reason:
        print(f"Reason: {action.reason}")
    try:
        answer = input("Allow this action? [y/N]: ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().casefold() in {"y", "yes"}


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ArsiDesk."""
    parser = argparse.ArgumentParser(
        prog="arsidesk",
        description="Run an ArsiDesk desktop automation task from the command line.",
    )
    parser.add_argument(
        "instruction",
        nargs="?",
        help="Task instruction for the agent. Prompts interactively if omitted.",
    )
    parser.add_argument(
        "--provider",
        default=None,
        help="LLM provider name (e.g. groq, gemini, openai). Defaults to ARSIDESK_LLM_PROVIDER or groq.",
    )
    parser.add_argument(
        "--fallback-provider",
        action="append",
        default=[],
        help="Fallback LLM provider if primary times out or fails (can be specified multiple times).",
    )
    parser.add_argument(
        "--llm-timeout",
        type=float,
        default=30.0,
        help="Timeout in seconds for each LLM API call (default: 30).",
    )
    parser.add_argument(
        "--observe-timeout",
        type=float,
        default=15.0,
        help="Timeout in seconds for full UI observation before falling back to light mode (default: 15).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress step-by-step console logs.",
    )
    parser.add_argument(
        "--task-id",
        default=None,
        help="Optional task identifier (auto-generated if omitted).",
    )
    parser.add_argument(
        "--plan",
        action="append",
        default=[],
        help="Optional plan step (can be specified multiple times).",
    )
    parser.add_argument(
        "--scope",
        action="append",
        default=[],
        help="Authorized file/folder scope (can be specified multiple times).",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=10,
        help="Maximum observe-plan-execute iterations (default: 10).",
    )
    parser.add_argument(
        "--allow-replace-delete",
        action="store_true",
        help="Enable replace/delete actions (still subject to individual approval).",
    )
    parser.add_argument(
        "--vision-fallback",
        action="store_true",
        help="Allow screenshot fallback when UIA observation is empty or truncated.",
    )
    parser.add_argument(
        "--db-path",
        default="dataset/arsidesk.db",
        help="SQLite database path for local traces and personal memory (default: dataset/arsidesk.db).",
    )
    parser.add_argument(
        "--replay",
        default=None,
        help="Replay a previously completed, verified trace by task_id (checked against current policy).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Print the final AgentState as JSON.",
    )
    return parser


def _build_llm_router(default_provider: Optional[str]) -> LLMRouter:
    """Create an LLMRouter and register any available provider implementations."""
    if hasattr(LLMRouter, "with_defaults"):
        return LLMRouter.with_defaults(default_provider=default_provider)

    router = LLMRouter(default_provider=default_provider)
    try:
        from arsidesk.llm.gemini import GeminiProvider  # type: ignore[attr-defined]

        router.register("gemini", GeminiProvider())
    except ImportError:
        pass
    try:
        from arsidesk.llm.openai import OpenAIProvider  # type: ignore[attr-defined]

        router.register("openai", OpenAIProvider())
    except ImportError:
        pass
    return router


_PROVIDER_ENV_KEYS = {
    "groq": "GROQ_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
}


def _default_fallback_providers(primary: str) -> List[str]:
    return [
        name
        for name, env_key in _PROVIDER_ENV_KEYS.items()
        if name != primary and os.getenv(env_key)
    ]


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse CLI arguments, run the ArsiDesk agent graph, and print the outcome."""
    if load_dotenv is not None:
        load_dotenv()
        local_env = Path(__file__).resolve().parent / ".env"
        if local_env.exists():
            load_dotenv(local_env)

    args = build_parser().parse_args(argv)
    if not args.quiet:
        logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr, force=True)

    store = LocalStore(args.db_path)
    executor = ActionExecutor(ToolRouter())
    policy_engine = PolicyEngine(
        PolicyConfig(
            allow_replace_delete=args.allow_replace_delete,
            authorized_scope=list(args.scope),
        )
    )

    if args.replay:
        saved = store.get_trace(args.replay)
        if saved is None:
            print(f"Error: trace {args.replay!r} not found in {args.db_path}.", file=sys.stderr)
            return 1
        try:
            result = replay_trace(
                saved,
                executor=executor,
                policy_engine=policy_engine,
                approval_callback=prompt_user_approval,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.json_output:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(f"Replay {result['task_id']} finished with status: {result['status']}")
        return 0 if result.get("status") == "completed" else 1

    instruction = args.instruction
    if not instruction:
        try:
            instruction = input("Instruction: ").strip()
        except (EOFError, KeyboardInterrupt):
            return 1
    if not instruction:
        print("Error: an instruction is required.", file=sys.stderr)
        return 2

    os.environ["ARSIDESK_LLM_TIMEOUT"] = str(args.llm_timeout)
    router = _build_llm_router(args.provider)
    try:
        router.get()
    except KeyError as exc:
        print(
            f"Error: {exc}. Implement GeminiProvider in apps/agent/src/arsidesk/llm/gemini.py "
            "or OpenAIProvider in apps/agent/src/arsidesk/llm/openai.py.",
            file=sys.stderr,
        )
        return 1

    fallbacks = list(args.fallback_provider) or _default_fallback_providers(router.default_provider)
    planner = TaskPlanner(router, fallback_providers=fallbacks)
    memory = PersonalMemory(store).as_dict()
    graph = ArsiDeskGraph(
        planner=planner,
        executor=executor,
        policy_engine=policy_engine,
        approval_callback=prompt_user_approval,
        observe_timeout=args.observe_timeout,
        enable_vision_fallback=args.vision_fallback,
        enable_tool_discovery=True,
    )

    initial_state: AgentState = {
        "task_id": args.task_id or f"task-{uuid.uuid4().hex[:8]}",
        "instruction": instruction,
        "plan": list(args.plan),
        "authorized_scope": list(args.scope),
        "memory": memory,
        "max_iterations": args.max_iterations,
    }

    result = graph.invoke(initial_state)
    store.save_trace(
        task_id=initial_state["task_id"],
        instruction=instruction,
        status=result.get("status", "unknown"),
        events=list(result.get("trace_events", [])),
    )

    if args.json_output:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = result.get("status", "unknown")
        events = result.get("trace_events", [])
        print(f"Task {initial_state['task_id']} finished with status: {status} ({len(events)} trace step(s))")
        if result.get("error"):
            print(f"Error: {result['error']}", file=sys.stderr)
        elif status != "completed" and events:
            last_verify = (events[-1].get("verification") or {}).get("details")
            if last_verify:
                print(f"Last step detail: {last_verify}", file=sys.stderr)

    return 0 if result.get("status") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
