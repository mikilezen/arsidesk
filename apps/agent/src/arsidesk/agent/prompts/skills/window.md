# Windows 11 Window Management Skill (`window`)

Target: Windows 11 desktop window management across any open application (Word, Excel, PowerPoint, Outlook, File Explorer, browsers, and other supported desktop windows).
Use general CUA actions (`open_app`, `focus_window`, `set_window_state`, `click`, `double_click`, `right_click`, `type`, `key`, `select_option`, `toggle`, `scroll`, `wait_for`, `assert`, `checkpoint`) grounded in the scraped UI tree from `computer.observe`.

## Observation & Grounding
- Call `computer.observe` with `include_screenshot=False` before managing windows.
- Always check:
  - `observation.ui.open_windows` — exact titles of every open window (never guess titles).
  - `observation.ui.window` — active window `name`, `state` (`minimized` / `maximized` / `normal`), and `box` (position & size coordinates).
  - `observation.ui.focused` — control currently holding keyboard focus.
- **Never repeat `open_app`** for an app that is already listed in `observation.ui.open_windows`. Use `focus_window` with the exact observed window title instead.
- If a window is `minimized`, restore it (`set_window_state` with `{"state": "normal"}` or `{"state": "maximized"}`) before clicking inside it or typing.

## 1. Window States: Short vs. Long Minimize, Maximize & Restore

| Goal | Action / Hotkey | Behavior |
| --- | --- | --- |
| Minimize one window (CUA) | `set_window_state` `{"state": "minimized"}` | Cleanest way to minimize the active window |
| Minimize one window (hotkey) | `key` `win+down` | From `maximized` → `normal` first; press again → `minimized` |
| Restore to normal size | `set_window_state` `{"state": "normal"}` | Restores from `minimized` or `maximized` |
| Maximize active window | `set_window_state` `{"state": "maximized"}` or `key` `win+up` | Fills the current monitor |
| Maximize vertically only | `key` `win+shift+up` | Keeps width, stretches height top-to-bottom (`win+shift+down` restores) |
| Minimize all except active | `key` `win+home` | Clears background clutter while keeping the focused window open (press again to restore) |
| **Long minimize** (minimize all windows) | `key` `win+m` | Minimizes every minimizable window to the taskbar |
| Restore after `win+m` | `key` `win+shift+m` | Restores all windows that were minimized by `win+m` |
| Toggle Show Desktop | `key` `win+d` | Minimizes/hides all windows (press again to bring them all back) |
| Temporary desktop peek | `key` `win+,` | Peeks at the desktop while held; releases back to windows |
| Toggle window via taskbar | `click` taskbar icon of the app | Minimizes if active, restores/focuses if minimized or in background |

## 2. Split Screen & Default Hover-Restore Snap Layouts

Windows 11 provides **Snap Layouts** by default when you hover over the **Maximize / Restore** button in the top-right corner of a window (between Minimize and Close).

### Hover Over Maximize / Restore (Default Split Options)
- Move/hover over the window's **Maximize / Restore** button (`name` typically `Maximize` or `Restore` in the title bar UIA tree).
- A **Snap Layouts** popup appears automatically with split-screen templates:
  1. **50 / 50** (2 equal vertical halves)
  2. **66 / 33** (wide left + narrow right)
  3. **3 columns** (equal thirds on wide displays)
  4. **Primary + 2 stacked** (large left + top-right + bottom-right)
  5. **4 quadrants** (2×2 grid)
  6. **Top / Bottom** (horizontal stack, depending on monitor aspect ratio)
- Clicking any zone snaps the current window into that slot and triggers **Snap Assist** for the remaining slots.

### Keyboard Trigger for Snap Layouts (`Win+Z`) — Preferred for Agent
Keyboard snapping is more reliable than hovering when operating via CUA without screenshots:
1. Focus the target window (`focus_window`).
2. Press `key` `win+z` to open the exact same **Snap Layouts** overlay.
3. Press the layout number key (e.g., `1`, `2`, `3`, `4`...) then the zone number key shown in the overlay.
4. Select the partner window when **Snap Assist** appears (arrow keys + `enter` or `click`).

### Fast Split-Screen Hotkeys (`Win+Arrow`)
| Layout | Hotkey Sequence |
| --- | --- |
| Snap Left Half (50%) | `key` `win+left` |
| Snap Right Half (50%) | `key` `win+right` |
| Top-Left Quadrant (25%) | `key` `win+left`, then `key` `win+up` |
| Bottom-Left Quadrant (25%) | `key` `win+left`, then `key` `win+down` |
| Top-Right Quadrant (25%) | `key` `win+right`, then `key` `win+up` |
| Bottom-Right Quadrant (25%) | `key` `win+right`, then `key` `win+down` |
| Maximize | `key` `win+up` (twice if snapped to bottom corner) |
| Restore / Unsnap | `key` `win+down` |

> **Tip:** To exit a split layout cleanly, press `win+down` or click the **Restore** button.

## 3. Drag & Drop Window Management

Standard Windows 11 mouse/pointer drag gestures:
- **Snap Left / Right (50/50):** Drag the title bar until the pointer touches the left or right screen edge; release when the translucent outline appears.
- **Snap Quarter (2×2):** Drag the title bar into any of the four screen corners.
- **Maximize:** Drag the title bar to the top-center edge.
- **Top-Center Snap Bar:** Drag a window slightly toward the top-center bar in Windows 11 to reveal all **Snap Layouts** visually and drop directly into any zone.
- **Unsnap / Float:** Drag a snapped or maximized window's title bar away from the edge to restore its normal floating size.
- **Resize Split Divider (Snap Resize):** Drag the shared border between two snapped windows to shrink one and expand the other together.
- **Detach / Attach Tabs:** Drag a browser or File Explorer tab out of the tab bar to create a new window; drag it back into another tab bar to merge.
- **Drag Files / Content Between Windows:** Dragging files across split File Explorer windows moves (same drive) or copies (different drive); **always** check ArsiDesk policy rules before moving, copying, or replacing files.

> **Agent Preference:** Because drag-and-drop depends on screen coordinates, prefer **`win+arrow`**, **`win+z`**, **`set_window_state`**, and **`focus_window`** first. Verify position/size changes via `observation.ui.window.box`.

## 4. Pro Hotkey Cheat Sheet

### Switching & Multitasking
| Hotkey | Action |
| --- | --- |
| `alt+tab` | Switch to the previously active window |
| `alt+shift+tab` | Cycle backward through open windows |
| `ctrl+alt+tab` | Keep the Alt+Tab switcher open until selection |
| `win+tab` | Open **Task View** (all windows + virtual desktops) |
| `alt+esc` | Cycle through windows in the order they were opened |
| `win+1` … `win+9` | Switch to (or launch) the 1st–9th app pinned on the taskbar |
| `win+shift+1` … `win+shift+9` | Open a **new instance** of that taskbar app |
| `win+alt+1` … `win+alt+9` | Open the jump list (recent files/tasks) of that taskbar app |
| `win+t` | Cycle focus across taskbar icons (`enter` to activate) |

### Virtual Desktops
| Hotkey | Action |
| --- | --- |
| `win+ctrl+d` | Create a new virtual desktop |
| `win+ctrl+left` / `win+ctrl+right` | Switch between previous / next virtual desktop |
| `win+ctrl+f4` | Close the current virtual desktop (moves its windows to an adjacent desktop) |

### Multi-Monitor
| Hotkey | Action |
| --- | --- |
| `win+shift+left` | Move active window to the monitor on the left |
| `win+shift+right` | Move active window to the monitor on the right |
| `win+p` | Choose display mode (PC screen only, Duplicate, Extend, Second screen only) |

### Window System Menu & Closing
| Hotkey | Action |
| --- | --- |
| `alt+space` | Open the window system menu (`R` Restore, `M` Move, `S` Size, `N` Minimize, `X` Maximize, `C` Close) |
| `alt+f4` | Close the active window (or prompt shutdown when desktop is focused) |
| `ctrl+w` / `ctrl+f4` | Close the active tab or inner document without closing the whole app |
| `f11` | Toggle full-screen mode (browsers, File Explorer, supported apps) |

### Search & Quick Navigation
| Hotkey | Action |
| --- | --- |
| `win` | Open Start menu (start typing to search) |
| `win+s` | Open Windows Search directly |
| `win+e` | Open File Explorer |
| `win+r` | Open Run dialog |
| `win+x` | Open Quick Link menu (Terminal, Disk Management, Settings, Task Manager, etc.) |
| `win+v` | Open Clipboard History |
| `win+i` | Open Windows Settings |
| `win+l` | Lock the PC |
| `ctrl+shift+esc` | Open Task Manager |

## 5. Common Pro Multi-Window Workflows

1. **Side-by-Side Workspace (e.g., Word + Excel, or Explorer + Word)**
   - Check `observation.ui.open_windows`; use `focus_window` for already-open apps (only `open_app` if missing).
   - Focus the first window → `key` `win+left` (verify `box` moved to left half).
   - Focus the second window → `key` `win+right` (verify `box` moved to right half).
   - To copy/compare values, alternate `focus_window` between the two exact window titles and verify `observation.ui.focused` before typing.

2. **3- or 4-Window Layout via Snap Layouts**
   - Focus the primary window → `key` `win+z` (or hover the `Maximize`/`Restore` button in the title bar).
   - Pick the 3-column or 4-quadrant layout and assign each window using its zone number or `win+left/right` + `win+up/down`.
   - Re-observe `open_windows` and confirm each window's `box` does not overlap unexpectedly.

3. **Clear Clutter ("Long Minimize") & Return**
   - To focus on one window only: `key` `win+home`.
   - To minimize everything: `key` `win+m` (restore later with `win+shift+m`).
   - To toggle desktop visibility quickly: `key` `win+d`.

4. **Recover a Minimized, Hidden, or Off-Screen Window**
   - First try `focus_window` with the exact title from `observation.ui.open_windows`, then `set_window_state` `{"state": "normal"}` or `{"state": "maximized"}`.
   - If the window is off-screen on a disconnected monitor:
     - Press `key` `win+shift+left` or `win+shift+right` to pull it onto the active monitor, **or**
     - Press `key` `alt+space`, press `m` (Move), tap an arrow key, and press `enter`.

5. **Quick Window Search When Many Windows Are Open**
   - Read `observation.ui.open_windows` first in ArsiDesk (fastest and exact).
   - For interactive multitasking, use `win+tab` (Task View) or `ctrl+alt+tab` to inspect all open windows at once.

## 6. Verification
- After **every** snap, minimize, restore, maximize, move, or switch action, re-observe via `computer.observe`:
  - Confirm `observation.ui.window.name` matches the intended window.
  - Confirm `observation.ui.window.state` matches (`normal`, `maximized`, or `minimized`).
  - Confirm `observation.ui.window.box` reflects the expected left/right/quadrant bounds when splitting the screen.
- Never report a task as `done: true` until the final window state or requested outcome is verified in `observation`.

## 7. Safety Rules
- **Propose only:** The model proposes window and shortcut actions; the Policy Engine authorizes them.
- **No blind destructive closing:** Do not press `alt+f4` or click `Close` on windows with unsaved work, and never confirm `Don't Save`, `Replace`, or `Delete` prompts without explicit policy authorization.
- **Drag-and-drop file actions:** Moving, copying, or replacing files between split windows must pass the same policy checks (source **and** destination) as any other file operation.
- **Respect rejections:** If a user rejects a window/close/file action, do not retry the equivalent operation through a different hotkey, menu, or tool during the current task.
- **No dangerous system shortcuts:** Do not trigger `win+l` (lock), shutdown, restart, or sign-out actions unless explicitly requested and authorized.
