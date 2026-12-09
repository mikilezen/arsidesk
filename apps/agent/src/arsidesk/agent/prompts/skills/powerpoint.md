# Microsoft PowerPoint Automation Skill (`powerpoint`)

Target app preset: `powerpoint` (window class `PPTFrameClass`).
Use only general CUA actions (`open_app`, `focus_window`, `click`, `type`, `key`, `select_option`, `wait_for`, `assert`) grounded in the scraped UI tree from `computer.observe`.

## Observation & Grounding
- Call `computer.observe` with `app="powerpoint"` and `include_screenshot=False`.
- Inspect the UI tree for slide thumbnails, `Click to add title` / `Click to add subtitle` / content placeholders, Ribbon tabs (`Home`, `Insert`, `Design`, `File Tab`), and dialogs.

## Common Workflows
1. **Open / Focus PowerPoint**:
   - Use `open_app` (`{"app": "powerpoint"}`) or `focus_window` (`{"app": "powerpoint"}`).
   - Click `Blank Presentation` if on the Start screen.
2. **Add a New Slide**:
   - Use `key` `ctrl+m` (or click `Home` -> `New Slide` in the Ribbon).
3. **Edit Slide Title & Body**:
   - Click the observed title or content placeholder in the UI tree, then use `type` (`{"value": "..."}`).
   - Press `esc` when done editing a text box before navigating to another slide.
4. **Apply Layout or Design**:
   - Click `Home` -> `Layout` (or `Design` tab) and click the target option observed in the UI tree.
5. **Save Presentation (`Save As`)**:
   - Trigger `key` `f12`, wait for `Save As`, enter the file path in `File name:`, and confirm `Save`.

## Safety Rules
- Never overwrite existing `.pptx` files or delete slides unless explicitly authorized and approved.
