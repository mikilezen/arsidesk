<div align="center">
 
<img src="assets/brand/arsidesk_logo_svg.svg" alt="ArsiDesk logo" width="140">
 
# ArsiDesk
 
**An open-source AI agent for Windows desktop automation.**
 
**[Download for Windows](https://github.com/mikilezen/arsidesk/releases)**
 
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/Platform-Windows%2011-blue.svg)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://www.python.org/)
![Status](https://img.shields.io/badge/Status-Public%20Beta-orange.svg)
 
</div>
 
> **Status: Public Beta.** ArsiDesk is open source and under active development. Some features are still being improved and may change. Try it on test files first.
 
ArsiDesk completes tasks on your Windows computer from a plain-language instruction. It opens applications, clicks, types, and works across them while you watch. It checks permissions before every sensitive action and verifies each result.

## Demo

![ArsiDesk desktop demo](assets/demo/arsidesk-demo.gif)

## Example tasks
 
- Create a formatted Word report
- Fix the layout of a PowerPoint
- Add values to an Excel sheet
- Organize files in a folder by type
- Send a file to a contact (always needs your approval)
 
## Install
 
Requires Windows 11.
 
1. Download the Windows installer from [Releases](https://github.com/mikilezen/arsidesk/releases).
2. Run the installer.
 
## Set up your model
 
Open Settings before your first task. Add your API key, choose the model provider, and choose the AI model name.
 
## Run from source
 
Requires Windows 11, Node.js, and Python 3.11 or newer.
 
```powershell
git clone https://github.com/mikilezen/arsidesk.git
cd arsidesk/apps/desktop
npm install
npm start
```
 
`npm start` launches the Electron app, and the Python agent starts automatically. Then set up your model in Settings.
 
## How it stays safe
 
The AI model only proposes an action. It cannot run it. Every action goes through this path:
 
```mermaid
flowchart TD
  A[Your instruction] --> B[Plan the task]
  B --> C[AI proposes an action]
  C --> D[Classifier: action type and risk score]
  D --> E[Policy engine: permissions and rules]
  E --> F{Decision}
  F -- Allowed --> I[Run through the Windows GUI]
  F -- Needs approval --> G{You approve?}
  F -- Denied --> H[Stop this action]
  G -- Yes --> I
  G -- No --> H
  I --> J[Verify result and record in Trace]
  J --> K{More actions?}
  K -- Yes --> C
  K -- No --> L[Task complete]
```
 
- A small ML classifier labels each action (read, create, edit, move, rename, replace, delete) and gives it a risk score. The classifier cannot allow anything.
- A separate policy engine makes the final decision.
- If you reject an action, the agent stops. It cannot retry the action through another tool or route.
- Replace and delete are off by default.
- ArsiDesk always shows the exact file and recipient before it sends a file outside the computer.
 
| Action | Default rule |
|---|---|
| Read | Allowed only in folders you authorize |
| Create | Allowed in an authorized location |
| Edit | Needs approval if the target is sensitive or the edit is big |
| Move / Rename | Source and destination are both checked |
| Replace / Delete | Off by default; needs individual approval if turned on |
| Send / Share | Always needs individual approval |
 
## Features
 
- Controls Windows applications through the screen, including Word, Excel, PowerPoint, and File Explorer.
- Classifies and scores the risk of every action, then enforces permissions in a separate policy engine.
- Verifies the result after each action.
- Records every step, approval, and result in Trace.
- Keeps editable personal and team memory.
- Replays earlier successful traces, checking them again against current permissions.
 
## Tech
 
Electron desktop app, Python agent, Pydantic, Windows UI Automation, and OpenAI and Google Gemini models.
 
## Feedback
 
Found a bug or have an idea? [Open an issue](https://github.com/mikilezen/arsidesk/issues).
 
## License
 
MIT. See [LICENSE](LICENSE).
 
