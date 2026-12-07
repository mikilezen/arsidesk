# ArsiDesk Architecture

This document describes the ArsiDesk system architecture and the action-and-permission flow. It follows the ArsiDesk project proposal and the Mermaid system diagram supplied for this document. It does not define a different architecture.

The project targets Windows 11. ArsiDesk accepts natural-language instructions, plans supported computer tasks, performs them mainly through visible graphical user interface (GUI) interaction, checks permissions before each action, verifies results, and records task activity in Trace.

## System Architecture

The diagram below is the supplied ArsiDesk system architecture. The user interface, agent, desktop observation, task planning, action validation, risk classification, permission checks, execution tools, verification, Trace, and storage are shown as separate parts of one system.

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#ffffff",
    "mainBkg": "#ffffff",
    "primaryColor": "#ffffff",
    "primaryTextColor": "#202020",
    "primaryBorderColor": "#777777",
    "secondaryColor": "#ffffff",
    "tertiaryColor": "#ffffff",
    "lineColor": "#555555",
    "clusterBkg": "#ffffff",
    "clusterBorder": "#999999",
    "fontFamily": "Arial",
    "fontSize": "12px"
  },
  "flowchart": {
    "htmlLabels": true,
    "curve": "linear",
    "nodeSpacing": 18,
    "rankSpacing": 22,
    "padding": 6
  }
}}%%

flowchart TB
    U(["USER"]) --> UI["Electron Desktop Interface<br/>Chat · Workspace · Trace · Approval"]

    UI --> AG["Agent Orchestrator<br/>LangGraph"]
    AG --> OBS["Desktop Observation<br/>Screenshot · UI Tree"]
    OBS --> PLAN["Task Planner"]
    PLAN --> ACT["Structured Action<br/>Pydantic Validation"]

    ACT --> RISK["Risk Classifier"]
    RISK --> POLICY["Policy and Permission Engine"]
    POLICY --> GATE{"Execution Decision"}

    GATE -->|Approval required| HITL["Human Approval"]
    HITL -->|Approve| EXEC["Action Executor"]
    HITL -->|Reject| STOP["Stop Execution"]
    GATE -->|Allowed| EXEC
    GATE -->|Denied| STOP

    EXEC --> ROUTER["Tool Router"]
    ROUTER --> UIA["Windows UI Automation"]
    ROUTER --> SKILLS["Office Skills / MCP"]
    UIA --> APPS["Windows Applications<br/>Word · Excel · PowerPoint · Explorer"]
    SKILLS --> APPS

    APPS --> VERIFY["Result Verification"]
    VERIFY --> TRACE["Audit Log and Trace"]
    VERIFY -. Failure / Replan .-> PLAN
    TRACE --> UI

    PLAN <--> LLM["OpenAI / Gemini"]
    AG <--> LOCAL[("Local SQLite")]
    TRACE <--> API["FastAPI Backend"]
    API <--> DB[("Supabase PostgreSQL")]

    classDef standard fill:#ffffff,stroke:#666666,color:#111111,stroke-width:1px;
    classDef safety fill:#ffffff,stroke:#888888,color:#111111,stroke-width:1.2px;
    classDef storage fill:#ffffff,stroke:#555555,color:#111111,stroke-width:1.2px;

    class U,UI,AG,OBS,PLAN,ACT,ROUTER,UIA,SKILLS,APPS,VERIFY,TRACE,LLM,API standard;
    class RISK,POLICY,GATE,HITL,EXEC,STOP safety;
    class LOCAL,DB storage;

    style U fill:#ffffff,stroke:#333333,color:#111111
    style STOP fill:#ffffff,stroke:#777777,color:#111111
```

### Main runtime path

1. The user enters a task in the Electron desktop interface.
2. The LangGraph agent orchestrator coordinates the task and desktop observation.
3. Desktop observation provides screenshots and the user-interface tree to the task planner.
4. The task planner uses the selected language model provider (OpenAI or Gemini) to interpret the request and prepare the next action.
5. The proposed action is represented as structured data and validated with Pydantic.
6. The risk classifier assigns an action category and risk estimate. It does not grant permission.
7. The policy and permission engine decides whether the action is allowed, needs individual user approval, or is denied.
8. An authorized action reaches the action executor and tool router. The router uses Windows UI Automation or the selected Office skills/MCP connection.
9. The operation is performed in a supported Windows application and its result is checked.
10. The result and action history are recorded in Trace and shown in the desktop interface. A failure can return the task to planning for another plan.

## Action and Permission Flow

This is the second diagram: it describes the decision process for each proposed action. It is separate from the system component diagram above. Every proposed action must pass through classification and the policy engine before execution.

```mermaid
%%{init: {
  "theme": "base",
  "themeVariables": {
    "background": "#ffffff",
    "mainBkg": "#ffffff",
    "primaryColor": "#ffffff",
    "primaryTextColor": "#202020",
    "primaryBorderColor": "#777777",
    "secondaryColor": "#ffffff",
    "tertiaryColor": "#ffffff",
    "lineColor": "#555555",
    "clusterBkg": "#ffffff",
    "clusterBorder": "#999999",
    "fontFamily": "Arial",
    "fontSize": "12px"
  },
  "flowchart": {
    "htmlLabels": true,
    "curve": "linear",
    "nodeSpacing": 18,
    "rankSpacing": 22,
    "padding": 6
  }
}}%%

flowchart TB
    START(["1. User Instruction"]) --> PLAN["2. Plan Task<br/>LLM interprets the request and retrieves relevant memory"]
    PLAN --> PROPOSE["3. Propose Action<br/>Target · Operation · Reason"]
    PROPOSE --> CLASSIFY["4. Lightweight ML Classifier<br/>Action category · Risk score"]
    CLASSIFY --> POLICY["5. Policy Engine<br/>Checks permissions and risk rules"]
    POLICY --> DECISION{"Policy Decision"}

    DECISION -->|Allowed| EXECUTE["Execute Action<br/>Through Windows GUI"]
    DECISION -->|Approval required| APPROVAL["User Approval<br/>Display the proposed action details"]
    DECISION -->|Denied| STOP["Stop This Action<br/>Do not execute the denied operation"]

    APPROVAL --> USER_DECISION{"User approves?"}
    USER_DECISION -->|Approve| EXECUTE
    USER_DECISION -->|Reject| REJECTED["Stop This Action<br/>Block equivalent attempts for this task"]

    EXECUTE --> VERIFY["Verify Result<br/>Record the outcome in Trace"]
    VERIFY -->|Failure / Replan| PLAN
    VERIFY -->|Verified| MORE{"More task actions?"}
    MORE -->|Yes| PROPOSE
    MORE -->|No| DONE(["Task Complete"])

    classDef standard fill:#ffffff,stroke:#666666,color:#111111,stroke-width:1px;
    classDef safety fill:#ffffff,stroke:#888888,color:#111111,stroke-width:1.2px;
    class START,PLAN,PROPOSE,CLASSIFY,EXECUTE,VERIFY,MORE,DONE standard;
    class POLICY,DECISION,APPROVAL,USER_DECISION,STOP,REJECTED safety;
```

### Action decision rules

| Action | Initial policy treatment in the proposal |
| --- | --- |
| Read | Allowed only within the user's selected or otherwise authorized scope. |
| Create | Allowed within an authorized location; the output location is disclosed. |
| Edit | Requires approval when the target is sensitive or the edit is consequential. |
| Move / Rename | Policy checks apply to both source and destination; approval is requested when required. |
| Replace / Delete | Disabled by default; runs only if explicitly enabled and individually approved. |
| External send / share | Requires individual approval showing the exact file and recipient. |

The classifier only categorizes the action and estimates risk. The policy engine makes the authorization decision. A risk score does not authorize an operation by itself.

If the user rejects an action, that action stops. An equivalent operation must not be retried through another tool or execution route during the current task. A previous approval does not automatically approve a later action or a replayed action.

## Component Responsibilities and Planned Source Locations

The paths below come from the supplied ArsiDesk PowerShell folder-creation script. They describe the intended code locations; they are not a claim that implementation code already exists in those files.

| Component | Responsibility | Planned source locations |
| --- | --- | --- |
| Electron desktop interface | Provides Chat, Workspace, Trace, Memory, Settings, approval, stop, and voice-input screens. | [`apps/desktop/src/main/`](../apps/desktop/src/main/), [`apps/desktop/src/preload/`](../apps/desktop/src/preload/), [`apps/desktop/src/renderer/`](../apps/desktop/src/renderer/) |
| Agent orchestration and planning | Coordinates task execution, creates the plan, and represents proposed actions. | [`apps/agent/src/arsidesk/agent/`](../apps/agent/src/arsidesk/agent/), including `loop.py`, `planner.py`, and `schemas.py` |
| Language model providers | Provides the common model interface and OpenAI/Gemini provider selection. | [`apps/agent/src/arsidesk/llm/`](../apps/agent/src/arsidesk/llm/) |
| Desktop observation | Captures screenshots and reads the desktop user-interface tree. | [`packages/cua/src/arsidesk_cua/observe/`](../packages/cua/src/arsidesk_cua/observe/) |
| Structured action validation | Defines and validates action data before it reaches classification and policy checks. | `apps/agent/src/arsidesk/agent/schemas.py`; Pydantic is listed in the proposal's technology stack. |
| Risk classifier | Extracts action features, loads the classifier, and predicts an action category and risk score. | [`apps/agent/src/arsidesk/classifier/`](../apps/agent/src/arsidesk/classifier/), [`ml/`](../ml/) |
| Policy and permission engine | Applies scope and permission rules, handles approvals and rejections, and determines whether an action may run. | [`apps/agent/src/arsidesk/policy/`](../apps/agent/src/arsidesk/policy/) |
| Action executor and tool router | Runs an authorized action and selects its execution tool. | [`apps/agent/src/arsidesk/executor/`](../apps/agent/src/arsidesk/executor/) |
| Windows GUI automation | Observes and controls Windows interface elements and input. | [`packages/cua/src/arsidesk_cua/windows/`](../packages/cua/src/arsidesk_cua/windows/), [`packages/cua/src/arsidesk_cua/observe/`](../packages/cua/src/arsidesk_cua/observe/) |
| Office skills and MCP | Provides the planned Word, Excel, PowerPoint, and MCP integrations. | [`packages/cua/src/arsidesk_cua/office/`](../packages/cua/src/arsidesk_cua/office/), [`packages/cua/src/arsidesk_cua/mcp/`](../packages/cua/src/arsidesk_cua/mcp/) |
| Result verification | Checks the result of a supported operation. | [`apps/agent/src/arsidesk/verify/`](../apps/agent/src/arsidesk/verify/) |
| Trace and replay | Records action history and outcomes, supports review, and provides replay of successful traces subject to current policy checks. | [`apps/agent/src/arsidesk/trace/`](../apps/agent/src/arsidesk/trace/) |
| Personal and team memory | Stores editable personal and team memory records. | [`apps/agent/src/arsidesk/memory/`](../apps/agent/src/arsidesk/memory/) |
| Local storage and secrets | Provides local data storage and secret-handling code. | [`apps/agent/src/arsidesk/storage/`](../apps/agent/src/arsidesk/storage/) |
| Voice input | Converts voice input to text; voice is an input method, not a spoken conversational chatbot. | `apps/agent/src/arsidesk/voice/stt.py` and `apps/desktop/src/renderer/components/VoiceInput.tsx` |
| Cloud API and database access | Provides the FastAPI backend and the planned authentication, sync, and team-memory routes, connected to Supabase PostgreSQL as shown in the supplied diagram. | [`apps/cloud/src/arsidesk_cloud/`](../apps/cloud/src/arsidesk_cloud/), [`apps/agent/src/arsidesk/sync/`](../apps/agent/src/arsidesk/sync/) |

## Memory, Trace, and Storage

- **Personal memory** stores information about an individual user's recurring tasks and preferences.
- **Team memory** stores shared information that the user is authorized to manage. A memory record belongs to a user or a team, and ownership is checked before retrieval.
- **Trace** is separate from ordinary chat history. It records the actions performed, their order, the applications or resources involved, approval decisions, verification results, and final task status.
- **Replay** is limited to successful, verified traces. Replaying a trace does not reuse an earlier approval; the current policy checks apply again.
- **Local storage** is shown as SQLite in the supplied system diagram.
- **Cloud storage** is shown as a FastAPI backend connected to Supabase PostgreSQL in the supplied system diagram.

The diagram shows the connections between the agent and local SQLite, and between Trace, FastAPI, and Supabase PostgreSQL. It does not specify database table definitions or the detailed sync protocol.

## Supported Scope and Constraints

- Target operating system: Windows 11.
- Initial desktop applications: Microsoft Word, Excel, PowerPoint, and File Explorer, plus selected other desktop applications where supported.
- Main execution method: visible GUI interaction. Office skills, MCP servers, and direct tools/APIs may provide supporting operations, but they follow the same permission checks.
- Instruction input: text and voice in English, Amharic, Afaan Oromoo, and Tigrinya.
- Voice is an input method only; ArsiDesk is not designed as a spoken conversational chatbot.
- AI-powered functions require an internet connection and use the selected model provider.
- The first version supports selected applications and predefined task types; it does not promise to operate every desktop application.

Execution quality depends on the model, the current screen, the application layout, and the availability of accessible interface controls. Online model use may add delay and API cost.

## Testing and Evaluation

The proposal defines 20 predefined task scenarios covering document creation and editing, spreadsheet updates, presentation changes, file organization, and actions that require approval. The targets below are proposal targets, not measured results.

| Measure | Proposed evaluation |
| --- | --- |
| Task completion | Target: successfully complete at least 18 of the 20 scenarios. |
| Automation coverage | Exploratory target: up to 80% of eligible predefined operation steps in the test set. |
| Action classification | Confusion matrix, precision, recall, and F1-score for each action category. |
| Permission enforcement | Target: zero actions executed without required authorization. |
| Rejection enforcement | Target: zero rejected actions executed through any route. |
| Result verification | Compare ArsiDesk's completion status with independently checked task outcomes. |
| Efficiency | Compare task completion time with and without ArsiDesk, including approvals and corrections. |
| User feedback | Report usability and trust feedback together with the pilot participant count and limitations. |

## Technology Choices Shown in the Supplied Diagram

| Area | Technology shown |
| --- | --- |
| Desktop application | Electron |
| Agent orchestration | LangGraph |
| Structured action validation | Pydantic |
| Language model providers | OpenAI and Google Gemini |
| Windows interaction | Windows UI Automation |
| Application integration | Office skills and MCP |
| Local database | SQLite |
| Backend | FastAPI |
| Cloud database | Supabase PostgreSQL |

**Proposal alignment note:** The proposal's section 3.8 technology table names LangChain and AWS, while the supplied updated system diagram names LangGraph, FastAPI, and Supabase PostgreSQL. This architecture page follows the supplied diagram for the system design shown above; it does not rewrite the original proposal.

## Source Basis

- ArsiDesk final-year project proposal, Chapter 3: System Analysis and Design, especially sections 3.1–3.8 and Figures 3.1–3.2.
- ArsiDesk project folder-creation PowerShell script supplied for the planned source locations.
- The system architecture Mermaid diagram supplied for this document.
