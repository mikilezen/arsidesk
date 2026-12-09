# Microsoft Word Automation Skill (`word`)

Target app preset: `word` (window class `OpusApp`).
Use only general CUA actions (`open_app`, `focus_window`, `click`, `double_click`, `type`, `key`, `select_option`, `wait_for`, `assert`) grounded in the scraped UI tree from `computer.observe`.

## Observation & Grounding
- Call `computer.observe` with `app="word"` and `include_screenshot=False`.
- Inspect the UI tree for the document edit area, Ribbon tabs (`Home`, `Insert`, `Layout`, `File Tab`), and any open dialogs (`Save As`, `Word` confirmation prompts).

## Common Workflows
1. **Open / Focus Word**:
   - Use `open_app` with `{"app": "word"}` or `focus_window` with `{"app": "word"}`.
   - If a Start screen / Backstage appears, click `Blank document` or the requested file.
2. **Write & Format Text**:
   - Ensure the document body has focus (click the document edit control if needed).
   - Use `type` with `{"value": "..."}` for text entry and `key` for navigation/formatting (`enter`, `ctrl+b`, `ctrl+i`, `ctrl+u`).
   - For Ribbon commands, `click` the tab (e.g., `Home`, `Insert`) then `click` the target button observed in the UI tree.
3. **Save Document (`Save As`)**:
   - Trigger `key` `f12` (or click `File Tab` -> `Save As` -> `Browse`).
   - Wait for the `Save As` dialog (`wait_for`), type the target file path into the `File name:` field, and click `Save` (or press `enter`).
4. **Verify**:
   - Re-observe after editing or saving and confirm the window title or UI tree reflects the saved file name or expected content.

## Safety Rules
- Never overwrite an existing file or replace whole document contents without explicit policy authorization (`allow_overwrite` / `replace_existing` disabled by default).
