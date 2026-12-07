# ArsiDesk Project Instructions

These instructions apply to the ArsiDesk repository. Follow the user's request and the existing project files. Do not create a different architecture or expand the project beyond its stated scope.

## Read These Project Documents

Before changing design or behavior, use the relevant document:

- [`docs/architecture.md`](docs/architecture.md) — the ArsiDesk system architecture, the action-and-permission flow, component responsibilities, and planned source locations.
- [`docs/concepts.md`](docs/concepts.md) — the meaning and scope of tasks, actions, classification, permissions, approval, memory, Trace, replay, and voice input.
- [`.agent/navigation.md`](.agent/navigation.md) — where to start for a behavior and the test or evaluation locations listed in the project structure.

When a responsibility, flow, or requirement is unclear, check these documents. If they do not answer the question, ask the user instead of guessing.

## Project Scope

- ArsiDesk is a Windows 11 desktop application for carrying out selected computer tasks through visible graphical user interface (GUI) interaction.
- The desktop application uses Electron. The Python agent runtime is in `apps/agent/`, desktop automation is in `packages/cua/`, and the FastAPI service is in `apps/cloud/`.
- The supplied system diagram shows LangGraph for agent orchestration, OpenAI and Gemini as model providers, SQLite for local storage, and FastAPI connected to Supabase PostgreSQL for cloud services. Follow [`docs/architecture.md`](docs/architecture.md) for this supplied system design. Do not silently replace these choices.
- The initial supported desktop applications are Microsoft Word, Excel, PowerPoint, and File Explorer, with other selected applications only where supported.
- GUI interaction is the main way the agent performs computer operations. Office skills, MCP connections, and direct tools or APIs are supporting methods; they must follow the same permission checks.
- Users can provide text and voice instructions in English, Amharic, Afaan Oromoo, and Tigrinya. Voice is an input method only; ArsiDesk is not a spoken conversational chatbot.
- The project includes action classification, a separate policy and permission engine, result verification, editable personal and team memory, Trace, and replay of successful verified traces.
- Do not present planned capabilities or evaluation targets as completed features or measured results.

## Required Permission and Safety Rules

- The language model proposes plans and actions. It does not grant permission.
- The risk classifier categorizes a proposed action and estimates its risk. It does not approve or authorize the action.
- The policy engine makes the permission decision. Every proposed action must pass through the policy engine before execution, regardless of whether it uses GUI automation, an Office skill, MCP, or a direct tool/API.
- When an action requires approval, show the user the proposed action and its target. For external sending or sharing, the approval must identify the exact file and recipient.
- If the user rejects an action, stop it and block an equivalent attempt through another tool or route for the current task. Do not retry a rejected action by changing the execution method.
- Replace and delete actions are disabled by default. They may run only when explicitly enabled and individually approved.
- Read operations must stay within the user's selected or otherwise authorized scope. Move and rename checks must cover both the source and destination.
- A risk score is not permission. An earlier approval does not approve a later action or a replayed action.
- Replay only successful, verified traces, and check every replayed action against the current policy rules.
- Verify operation results and record the action outcome in Trace. Do not report a task as complete when its result has not been verified.
- Do not record passwords, authentication secrets, or unrelated sensitive content in Trace.

## Code Ownership

Keep code in the areas defined by the supplied project structure:

- `apps/desktop/` — Electron main process, preload, renderer pages, UI components, and language files.
- `apps/agent/src/arsidesk/agent/` — agent loop, task planning, and action schemas.
- `apps/agent/src/arsidesk/llm/` — the shared model interface and OpenAI/Gemini providers.
- `apps/agent/src/arsidesk/classifier/` and `ml/` — action features, classifier code, training, evaluation, and export.
- `apps/agent/src/arsidesk/policy/` — permission rules, scope checks, approval, rejection, and stop decisions.
- `apps/agent/src/arsidesk/executor/` — execution and tool routing.
- `packages/cua/src/arsidesk_cua/` — desktop observation, Windows UI Automation, Office operations, file operations, MCP client, and desktop test support.
- `apps/agent/src/arsidesk/verify/` — result checking.
- `apps/agent/src/arsidesk/trace/` — Trace recording, replay, and redaction.
- `apps/agent/src/arsidesk/memory/` — personal and team memory.
- `apps/agent/src/arsidesk/voice/` — voice-to-text input.
- `apps/agent/src/arsidesk/storage/` and `sync/` — local storage, secret handling, and cloud synchronization client.
- `apps/cloud/src/arsidesk_cloud/` — FastAPI startup, database access, schemas, and cloud routes.
- `evals/` — predefined task, safety, and rejection evaluation cases and their runner.

Use [`.agent/navigation.md`](.agent/navigation.md) to find the relevant owner before editing. Do not move responsibilities between these areas or change the supplied import boundaries without the user's approval.

## Working Rules

- First inspect the relevant source files, related callers, project documents, and existing tests. Do not edit based only on a filename or assumption.
- Make only the change the user requested. Keep it focused and make one change at a time.
- Do not rewrite or replace an entire file when a small targeted change is enough. Preserve working code and existing behavior outside the requested change.
- Do not add, remove, or replace frameworks, dependencies, services, folders, features, or supported applications unless the user asks for that change.
- Do not invent source files, test coverage, APIs, database tables, sync behavior, or implementation details that are not present in the code or project documents.
- The folder-creation script defines planned locations. A created file or test filename does not prove that its behavior has been implemented or tested. Check the file contents before relying on it.
- If instructions conflict, or a requested change would alter the architecture, permission rules, data ownership, or project scope, explain the conflict and ask the user before proceeding.
- Use clear names and straightforward code that match the neighboring files. Keep comments focused on why something is necessary.
- After editing, review the diff and the complete changed section for accidental changes. Report what changed and which checks were run; do not claim checks passed unless they were run successfully.

## Tests and Checks

The supplied CI configuration lists these Python checks:

```bash
ruff check .
lint-imports
pytest
```

Run the relevant existing test first when one is available, then the applicable project checks. The scaffold currently names `apps/agent/tests/unit/test_smoke_agent.py`, `apps/agent/tests/policy/test_rejection.py`, and `packages/cua/tests/test_smoke_cua.py`; inspect their contents because the scaffold may contain empty or import-only tests.

Do not invent Electron build, renderer test, or package-manager commands. The supplied desktop `package.json` does not define those scripts. Use a desktop command only after checking that it exists in the current project configuration.
