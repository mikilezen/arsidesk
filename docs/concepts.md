# ArsiDesk Concepts

This document explains the main ArsiDesk ideas and the words used in the project. It follows the ArsiDesk project proposal and the supplied system design. It does not introduce a different system design.

For the full component layout and the two system flows, read [Architecture](./architecture.md). Use this page to understand what the parts mean; use the architecture page to see how they connect.

## What ArsiDesk Is

ArsiDesk is a Windows 11 desktop application that accepts natural-language instructions and carries out selected computer tasks through the visible graphical user interface (GUI). The user can watch the application open, navigate, enter information, and perform supported operations.

The first supported work areas are Microsoft Word, Excel, PowerPoint, and common file-management tasks. Support for other desktop applications depends on the selected workflow and whether the application can be controlled reliably.

ArsiDesk is intended to finish selected computer tasks, not only produce text or give instructions. Its main execution method is GUI interaction. Office skills, MCP servers, and direct tools or APIs may assist, but they must follow the same permission checks.

## The Main Roles

| Part | Meaning in ArsiDesk |
| --- | --- |
| Electron desktop interface | The application the user works with. It provides Chat, Workspace, Trace, approval, and the other planned screens. |
| Agent orchestrator | Coordinates the task and the work of the agent components. The supplied system diagram names LangGraph. |
| Task planner | Interprets the requested outcome and prepares the next proposed operation. |
| Language model (LLM) | Helps interpret instructions and plan operations. OpenAI and Google Gemini are the proposed providers. The model proposes actions; it does not grant permission. |
| Desktop observation | Supplies information about the current desktop, including screenshots and the user-interface tree. |
| Structured action | A proposed operation represented in a defined data shape and checked with Pydantic before it proceeds. |
| Risk classifier | Assigns an action category and estimates its risk. It does not approve or block the operation. |
| Policy and permission engine | Makes the authorization decision using the action, its target, the applicable rules, and any required approval. |
| Human approval | A user decision requested when the policy requires individual approval. The request should identify the proposed action and its target. |
| Action executor and tool router | Carries out an authorized operation through the selected desktop-control method. |
| Result verification | Checks whether the intended operation succeeded. |
| Trace | Shows and records what happened during a task, including actions, decisions, verification, and outcome. |

## A Task and Its Actions

A *task* is the outcome the user asks ArsiDesk to achieve, such as creating a document or organizing a folder. A task may require several smaller *actions*.

An *action* is one proposed operation against a target resource. The proposal identifies these action categories:

- Read
- Create
- Edit
- Move
- Rename
- Replace
- Delete

The action proposal includes the target resource and the operation to be performed. The proposal's workflow checks each proposed action separately rather than treating approval at the start of a task as permission for every later operation.

## Classification Is Not Permission

The classifier and the policy engine have different jobs:

- The **risk classifier** categorizes the proposed operation and estimates its risk.
- The **policy engine** decides whether the operation may run, needs approval, or must be denied.

A risk score never authorizes an operation. The language model and classifier cannot grant themselves permission. The action must pass the policy check immediately before execution.

## Approval, Rejection, and Stopping

When the policy engine requires approval, ArsiDesk presents the proposed operation to the user. The user can approve or reject it.

If the user approves, the operation may proceed, subject to the policy decision. If the user rejects it, that operation stops. An equivalent operation must not be attempted through another tool or execution route during the current task.

The proposal sets these initial treatments:

| Action | Initial treatment |
| --- | --- |
| Read | Allowed only within the user's selected or otherwise authorized scope. |
| Create | Allowed within an authorized location; the output location is disclosed. |
| Edit | Approval is required when the target is sensitive or the edit is consequential. |
| Move / Rename | The source and destination are both checked; approval is requested when required. |
| Replace / Delete | Disabled by default; allowed only when explicitly enabled and individually approved. |
| External send / share | Requires individual approval showing the exact file and recipient. |

The final thresholds and category-specific rules are to be defined and tested during implementation. The architecture page describes the full action-and-permission flow.

## GUI-Based Computer Use

GUI-based computer use means operating applications through their visible interface, including screenshots, accessible interface elements, keyboard input, and pointer actions.

Windows UI Automation is part of the proposed Windows interaction approach. The project structure also includes observation code for screenshots and the user-interface tree, Office-specific code for Word, Excel, and PowerPoint, file operations, and MCP support.

The GUI remains the main execution method. A direct tool, API, Office skill, or MCP connection may support a workflow, but it must not bypass the policy engine or the action permission checks.

## Verification and Recovery

After an authorized operation runs, ArsiDesk checks the result. The system should report the outcome rather than assume that an action succeeded because a tool returned.

When verification identifies a failure, the task may return to planning so the next proposed operation can be considered. Any new proposed operation must pass through the action and permission process again.

## Memory

ArsiDesk has two planned memory types:

- **Personal memory** stores information about an individual user's recurring tasks and preferences.
- **Team memory** stores shared information that the user is authorized to manage.

Users should be able to view, edit, update, and delete saved memory records. Each record belongs to a user or a team, and ownership must be checked before the record is retrieved.

Memory is not the same as Trace. Memory holds reusable information; Trace records what happened during a task.

## Trace and Replay

Trace is the task activity record and review interface. It is separate from ordinary chat history. It records the order of operations, the applications or resources involved, approval decisions, verification results, and the final task status.

The proposal describes Trace entries with outcomes such as successful, failed, rejected, or pending. Replay is limited to earlier successful and verified traces. Replaying a trace does not reuse an old approval: current policy checks apply again to each action.

## Voice Input and Languages

ArsiDesk is planned to accept text and voice instructions in:

- English
- Amharic
- Afaan Oromoo
- Tigrinya

Voice is an input method only. ArsiDesk is not intended to be a spoken conversational chatbot.

## Storage and Connected Services

The supplied system diagram shows local SQLite storage connected to the agent. It also shows Trace connected to a FastAPI backend, with Supabase PostgreSQL behind that backend. The project folder plan includes local storage, a sync client, and cloud routes for authentication, synchronization, and team memory.

The diagram and the proposal's original technology table do not name exactly the same cloud and orchestration technologies. The current supplied diagram is represented in [Architecture](./architecture.md); the proposal's original technology choices are noted there rather than silently combined.

## Scope and Limits

ArsiDesk is a Windows 11 prototype for selected desktop tasks. It is not intended to operate every application or every possible computer task.

Execution depends on the language model, the current screen, the application's layout, and the availability of accessible interface controls. Model-based functions require an internet connection and may add delay and API cost.

The proposal defines 20 test scenarios and sets targets, including at least 18 successful tasks and an exploratory automation-coverage target of up to 80% of eligible steps in that test set. These are evaluation targets, not results already achieved and not claims about all computer work.

## Related Documentation

- [Architecture](./architecture.md) — the system component diagram, action-and-permission diagram, component responsibilities, and planned source locations.
- [Code navigation](../.agent/navigation.md) — where to start when changing a behavior and which test or evaluation locations are listed in the project structure.
