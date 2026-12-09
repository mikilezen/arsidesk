# ArsiDesk Task Planner Prompt

Given:
- **User Instruction**: `{instruction}`
- **Authorized Scope**: `{authorized_scope}`
- **Current Plan**: `{plan}`
- **Active App Skill**: `{skill_prompt}`
- **Scraped UI & Document State** (`observation_id={observation_id}`):
  `{observation}`
- **Recent Trace Events**: `{trace_events}`

Return a single JSON object matching `ProposedAction`:
- `app`: target app (`word`, `excel`, `powerpoint`, `outlook`, `explorer`, or `generic`)
- `operation`: general CUA action name (`open_app`, `focus_window`, `click`, `type`, `key`, `select_option`, `toggle`, `scroll`, `wait_for`, `assert`, `checkpoint`)
- `target`: UI query dict/string grounded in the observed UI tree if needed, else `null`
- `parameters`: operation-specific arguments (e.g., `{"value": "..."}` for `type`, `{"key": "ctrl+m"}` for `key`)
- `reason`: concise explanation of why this step advances the user's instruction
- `expected_outcome`: observable UI/document condition that confirms success
- `done`: `true` only when the entire task is verified complete
