<div align="center">

<img src="assets/brand/arsidesk_logo_svg.svg" alt="ArsiDesk logo" width="140">

# ArsiDesk

**An autonomous AI agent that operates your Windows computer through the screen, with your permission on every sensitive step.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/Platform-Windows%2011-blue.svg)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://www.python.org/)

</div>

> **Status:** in development. ArsiDesk is a final-year project at Arsi University. Not every feature below is finished yet.

## What it does

You write what you want in plain language. ArsiDesk opens the applications, clicks, types, and finishes the task while you watch. It does not run a sensitive action until the permission check allows it.

Example tasks:

- Create a formatted Word report
- Fix the layout of a PowerPoint
- Add values to an Excel sheet
- Organize files in a folder by type
- Send a file to a contact (always needs your approval)

## How it stays safe

The AI model only **proposes** an action. It cannot run it. Every action goes through this path:

```mermaid
flowchart TD
  A[User instruction] --> B[Plan task]
  B --> C[Propose action]
  C --> D[ML classifier: action type and risk score]
  D --> E[Policy engine: checks permissions and rules]
  E --> F{Approval required?}
  F -- Yes --> G[User approval]
  G -- No --> H[Stop this action]
  G -- Yes --> I[Execute through Windows GUI]
  F -- No, permitted --> I
  I --> J[Verify result and record in Trace]
  J --> K{More actions?}
  K -- Yes --> C
  K -- No --> L[Task complete]
```

- A small ML classifier labels each action (read, create, edit, move, rename, replace, delete) and gives a risk score. It cannot allow anything.
- A separate policy engine makes the final decision.
- If you reject an action, the agent stops. It cannot retry it through another tool or route.
- Replace and delete are off by default.
- Sending a file outside the computer always shows the exact file and recipient first.

| Action | Default rule |
|---|---|
| Read | Allowed only in folders you authorize |
| Create | Allowed in an authorized location |
| Edit | Needs approval if the target is sensitive or the edit is big |
| Move / Rename | Source and destination are both checked |
| Replace / Delete | Off by default; needs individual approval if turned on |
| Send / Share | Always needs individual approval |

## Features

- GUI-first control of Windows applications (Word, Excel, PowerPoint, File Explorer)
- Action classification and risk scoring
- Independent permission enforcement
- Result verification after each action
- Trace: a record of every step, approval, and result
- Editable personal and team memory
- Replay of earlier successful traces (checked again against current permissions)

## Tech

Electron desktop app, Python agent, Pydantic, Windows UI Automation, OpenAI and Google Gemini models.

## License

MIT. See [LICENSE](LICENSE).

Repository: <https://github.com/mikilezen/arsidesk>
