# Microsoft Excel Automation Skill (`excel`)

Target app preset: `excel` (window class `XLMAIN`).
Use only general CUA actions (`open_app`, `focus_window`, `click`, `type`, `key`, `select_option`, `wait_for`, `assert`) grounded in the scraped UI tree from `computer.observe`.

## Observation & Grounding
- Call `computer.observe` with `app="excel"` and `include_screenshot=False`.
- Inspect the UI tree for the `Name Box`, `Formula Bar`, sheet tabs, Ribbon tabs (`Home`, `Insert`, `Formulas`, `Data`, `File Tab`), and active dialogs.

## Common Workflows
1. **Open / Focus Excel**:
   - Use `open_app` (`{"app": "excel"}`) or `focus_window` (`{"app": "excel"}`).
   - Select `Blank workbook` if on the Start screen.
2. **Navigate to a Cell or Range**:
   - Use `key` `ctrl+g` to open `Go To` (or click the `Name Box` control in the UI tree), `type` the cell reference (e.g., `B2` or `A1:C5`), and press `enter`.
3. **Enter Values or Formulas**:
   - With the target cell active, use `type` with `{"value": "..."}` followed by `key` `enter` (down) or `tab` (right).
   - For formulas (e.g., `=SUM(B2:B10)`), verify the `Formula Bar` or cell value in the next observation.
4. **Switch Sheets**:
   - Click the target sheet tab element observed in the UI tree.
5. **Save Workbook (`Save As`)**:
   - Trigger `key` `f12`, wait for the `Save As` dialog, type the file path into `File name:`, and confirm `Save`.

## Safety Rules
- Do not overwrite existing workbooks or delete sheets/ranges unless explicitly authorized and approved.
