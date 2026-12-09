# Microsoft Outlook Automation Skill (`outlook`)

Target app preset: `outlook` (window class `rctrl_renwnd32` / `Olk`).
Use only general CUA actions (`open_app`, `focus_window`, `click`, `type`, `key`, `select_option`, `wait_for`, `assert`) grounded in the scraped UI tree from `computer.observe`.

## Observation & Grounding
- Call `computer.observe` with `app="outlook"` and `include_screenshot=False`.
- Inspect the UI tree for folder pane (`Inbox`, `Drafts`, `Sent Items`), message list, compose window fields (`To`, `Cc`, `Subject`, message body), and `Send` / `Attach File` buttons.

## Common Workflows
1. **Open / Focus Outlook**:
   - Use `open_app` (`{"app": "outlook"}`) or `focus_window` (`{"app": "outlook"}`).
2. **Read Within Authorized Scope**:
   - Only read messages or folders relevant to the user's instruction.
3. **Compose an Email Draft**:
   - Trigger `key` `ctrl+n` (or click `New Email` / `New mail` in the UI tree).
   - Click the `To` field, `type` the recipient address, press `tab` or click `Subject`, `type` the subject, then click the body area and `type` the body.
   - To attach a file, click `Attach File` -> `Browse This PC`, wait for the file picker, and select the authorized file.
4. **Sending Requires Explicit Approval**:
   - Always propose external send actions (`Send` button click or `ctrl+enter`) as `external_send` with exact `recipient` and `file_path` (if attaching) populated so the Policy Engine triggers individual user approval.

## Safety Rules
- **Never** send an email or external message without individual user approval showing the exact recipient and any attached file.
- If the user rejects sending, stop immediately and do not retry via another route.
