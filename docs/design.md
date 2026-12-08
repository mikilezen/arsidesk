---
version: "1.0"
name: "Alt / ArsiDesk (Linear-Native)"
source: "figma://EREVMFPlDBibAqMy5vN0jZ"
themes: ["dark", "light"]
colors:
  dark:
    canvas: "#09090a"
    panel: "#121213"
    elevated: "#161617"
    hover: "#222324"
    border: "#28282b"
    text-primary: "#e2e3e5"
    text-secondary: "#c3c3c7"
    text-muted: "#959597"
    primary: "#5e6ad2"
    primary-send-variant: "#a25ed2"
    link: "#adb8ff"
    status-failed-bg: "#3c1c25"
    status-failed-text: "#ffa5b0"
    status-pending-bg: "#342e18"
    status-pending-text: "#e5cb75"
  light:
    canvas: "#f3f3f5"
    panel: "#ffffff"
    elevated: "#f8f8fa"
    nav-active: "#e6e7eb"
    border: "#dadce2"
    text-primary: "#24252b"
    text-secondary: "#51535c"
    text-muted: "#686a73"
    primary: "#5e6ad2"
    primary-tint: "#eeeffc"
    link: "#5e6ad2"
    status-failed-bg: "#fde9ec"
    status-failed-text: "#a6243d"
    status-pending-bg: "#fff4d4"
    status-pending-text: "#82630b"
typography:
  sans: "Inter"
  base: 14
  scale:
    h1: { fontSize: "26px", lineHeight: "32px", fontWeight: 600, letterSpacing: "-0.5px" }
    h2: { fontSize: "20px", lineHeight: "24px", fontWeight: 600 }
    subtitle: { fontSize: "16px", lineHeight: "22px", fontWeight: 500 }
    brand: { fontSize: "15px", lineHeight: "22px", fontWeight: 600 }
    body: { fontSize: "14px", lineHeight: "22px", fontWeight: 400 }
    ui: { fontSize: "13px", lineHeight: "18px", fontWeight: 500 }
    meta: { fontSize: "12px", lineHeight: "18px", fontWeight: 500 }
    caption: { fontSize: "11px", lineHeight: "18px", fontWeight: 400 }
    badge: { fontSize: "10px", lineHeight: "18px", fontWeight: 500 }
layout:
  viewport: { width: "1320px", height: "900px" }
  sidebarWidth: "244px"
  mainPanel: { width: "1068px", height: "856px" }
  locationBarHeight: "44px"
  documentMaxWidth: "680px"
  inspectorWidth: "288px"
  agentToolbarHeight: "28px"
  spacingUnit: "4px"
rounded:
  xs: "2px"
  sm: "4px"
  md: "6px"
  lg: "8px"
  pill: "13px"
  full: "25px"
---

## 1. Overview

**Alt / ArsiDesk** (`from aletheis`) is a **Linear-native** desktop productivity and computer-use agent application designed for high-density task orchestration, execution history tracking, and reusable workflow traces.

- **Product Intent:** Desktop SaaS / AI computer-use agent workspace (`1320 × 900 px`).
- **Material Language:** Crisp, flat, hairline-bordered surfaces with zero drop shadows—relying on subtle tonal stepping and `1px solid` borders for visual hierarchy.
- **Interaction Philosophy:** Keyboard-first (`N` for New task, `⌘ Enter` to submit, `⌘ K` for global search) with full **Dark** and **Light** theme parity.

---

## 2. Colors

The palette pairs neutral, low-glare surfaces with a single Linear-inspired indigo-blue primary accent (`#5e6ad2`).

| Semantic Role | Dark Token | Light Token | Usage |
| :--- | :--- | :--- | :--- |
| **App Canvas / Sidebar** | `#09090a` | `#f3f3f5` | Outer window frame & left navigation rail |
| **Main Panel Surface** | `#121213` | `#ffffff` | Primary workspace container |
| **Elevated / Card / Input** | `#161617` | `#f8f8fa` | Task composer, example cards, search bar, secondary buttons, announcement card |
| **Active Nav / Hover** | `#161617` / `#222324` | `#e6e7eb` | Selected sidebar item & hovered row |
| **Hairline Border / Divider** | `#28282b` | `#dadce2` | Panel borders, card outlines, `1px` location bar divider |
| **Primary Text** | `#e2e3e5` | `#24252b` | Page titles, active nav items, primary row titles |
| **Secondary Text** | `#c3c3c7` | `#51535c` | Subtitles, card body copy, property values |
| **Muted / Meta Text** | `#959597` | `#686a73` | Placeholders, timestamps, section headers, keyboard hints |
| **Primary Accent** | `#5e6ad2` *(alt `#a25ed2`)* | `#5e6ad2` | Primary CTAs (`Copy`, compose shortcut, `send ↑`), active tint (`#eeeffc` in Light) |
| **Link Accent** | `#adb8ff` | `#5e6ad2` | Inline links (`File derectory`, `readmore`) |
| **Status: Failed** | BG `#3c1c25` / Text `#ffa5b0` | BG `#fde9ec` / Text `#a6243d` | `failed` pill in Activity & Trace details |
| **Status: Pending** | BG `#342e18` / Text `#e5cb75` | BG `#fff4d4` / Text `#82630b` | `pending` pill in Activity history |

---

## 3. Typography

All UI copy uses **Inter** (`Regular` 400, `Medium` 500, `SemiBold` 600). Do not substitute generic system fonts without preserving the exact metrics below.

| Token | Size / Line Height | Weight | Tracking | Usage |
| :--- | :--- | :--- | :--- | :--- |
| `h1` | `26px / 32px` | `600` (SemiBold) | `-0.5px` | Screen titles (`New task`, `History`, `Traces`, `Trace details`) |
| `h2` | `20px / 24px` | `500`–`600` | `0` | Empty state heading (`There is no Trace`) |
| `subtitle` | `16px / 22px` | `500` (Medium) | `0` | Sub-section headers |
| `brand` | `15px / 22px` | `600` (SemiBold) | `0` | Workspace name (`alt`, `arsidesk`) |
| `body` | `14px / 22px` | `400`–`500` | `0` | Task composer input, intro copy, section titles (`automate all this`) |
| `ui` | `13px / 18px` | `400`–`500` | `0` | Sidebar nav items, breadcrumbs, list titles, property values |
| `meta` | `12px / 18px` | `400`–`500` | `0` | Section labels (`Properties`, `Applications`), buttons, `Draft` |
| `caption` | `11px / 18px` | `400` (Regular) | `0` | Keyboard shortcuts (`N`, `⌘ Enter`, `⌘ K`), counts (`5`), `from aletheis` |
| `badge` | `10px / 18px` | `400`–`500` | `0` | Micro badges (`beta`, `NEW`) |

---

## 4. Layout

The desktop shell (`1320 × 900 px`) uses a fixed two-column split with a bottom status strip:

- **Left Sidebar (`244 × 900 px`):**
  - Top header: `24 × 24 px` logo mark, workspace title, switcher chevron, search icon (`15 × 15 px`), and `28 × 28 px` compose button.
  - Primary nav items: `228 × 30 px` rows (`left: 8px`, `14 × 14 px` icon at `left: 8px`, text at `left: 30px`).
  - Collapsible groups: `Workspace` (`Applications` with count `5`) and `Examples` (`Strategic planning`, `Objectives`, `Software verification`).
  - Footer: `from aletheis` caption + `Settings` nav item.
- **Main Panel (`1068 × 856 px`, offset `left: 244px, top: 8px`):**
  - **Location Bar (`1068 × 44 px`):** Left breadcrumb (`Workspace / <Page>` + status icon + `...`), right controls (`Draft` + prev/next arrows on `New task`, or `search ⌘ K` input on `Activity` / `Traces`), separated by a `1px` bottom divider.
  - **Content Area:** Centered `680 px` document/list column; optional right-hand `Task properties` inspector (`288 px` wide).
- **Agent Toolbar (`1068 × 28 px`, `top: 872px`):** Right-aligned computer-use status indicator (`Alt` / `ArsiDesk`).

---

## 5. Elevation and Depth

- **Flat Surface Stepping:** No `box-shadow` or blur-based elevation is used anywhere in the 10 screens.
- **Depth Hierarchy (3 levels):**
  1. **Level 0 (Shell):** `{colors.*.canvas}` (`#09090a` Dark / `#f3f3f5` Light)
  2. **Level 1 (Main Panel):** `{colors.*.panel}` (`#121213` Dark / `#ffffff` Light) + `1px solid {colors.*.border}`
  3. **Level 2 (Cards & Controls):** `{colors.*.elevated}` (`#161617` Dark / `#f8f8fa` Light) + `1px solid {colors.*.border}`

---

## 6. Shapes

| Token | Value | Applied To |
| :--- | :--- | :--- |
| `rounded.xs` | `2px` | Dark-mode brand logo mark |
| `rounded.sm` | `4px` | Micro badges (`beta`, `NEW`), status pills (`failed`, `pending`) |
| `rounded.md` | `6px` | Main panel, sidebar nav rows, composer box, example cards, buttons, search input |
| `rounded.lg` | `8px` | Outer window frame (`1320 × 900`), `What's new` announcement card |
| `rounded.pill`–`full` | `13px`–`25px` | Circular/pill icon buttons (`28 × 28`) and `16 × 16` user/workspace avatars |

---

## 7. Components

| Component | Dimensions & Anatomy | Variants / States |
| :--- | :--- | :--- |
| **Task Composer** | `648 × 160 px`, `6px` radius, `1px solid` border, `{elevated}` fill | Top-left `Type to talk` placeholder; bottom-left `+ Add context` (`107 × 28 px`); bottom-right `⌘ Enter` hint + `send ↑` (`65 × 28 px`) |
| **Example Card** | `648 × 108–132 px`, `6px` radius, `1px solid` border | `14 × 14` document icon, `13px` Medium title, `→` action icon, multi-line description |
| **Task Properties Inspector** | `288 px` right column | `Properties` (`Ready to start`, `Computer use`, `Personal workspace`), `Applications` (`PowerPoint`, `Word`, `Outlook`, `Excel`, `Files`), `Context` (`+ Add files or instructions`), `What's new` card (`270 × 116 px`) |
| **Activity History Row** | Full-width list row with `1px` bottom divider | Summary text, `Tools` + app icon, status pill (`failed` / `pending`), `~1hr ago` timestamp, optional `Output File directory` link; top item highlighted with `{elevated}` card fill |
| **Trace Timeline** | Left `18:30` timestamp column + vertical rail & circular dots | Step title, nested `tool_call open` + app icon chip, bottom `Copy` (primary `#5e6ad2`) and `Export data` (secondary) buttons |
| **Trace Library Row** | List row with `1px` divider | App icon, `14px`–`15px` title, muted subtitle, right-aligned `use →` button (`6px` radius) |
| **Global Search Input** | Top-right of Location Bar | Magnifying glass icon, `search` placeholder, right-aligned `⌘ K` shortcut |

---

## 8. Do's and Don'ts

- **Do** use flat surface stepping (`canvas` → `panel` → `elevated`) and `1px solid` borders instead of drop shadows.
- **Do** reserve `#5e6ad2` strictly for primary actions (`send ↑`, `Copy`, compose button) and primary links in Light mode.
- **Do** preserve `Inter` with `-0.5px` tracking on `26px` `h1` headings and `18px` line-height on compact `11px–13px` UI rows.
- **Don't** mix `#a25ed2` and `#5e6ad2` for primary CTAs in production—standardize on `#5e6ad2` across both themes.
- **Don't** ship detached inspector panels (`8:119`) or placeholder typos from the mock (`taces` → `traces`, `sucessfull` → `successful`, `File derectory` → `File directory`, `readmore` → `Read more`).

---

## Appendix: Figma Screen Inventory (10 Screens)

1. `Alt — Linear native / Dark` (`7:59`) & `Alt — Linear native / Light` (`10:182`)
2. `Activity history / Dark` (`11:2`) & `Activity history / Light` (`11:491`)
3. `Trace details / Dark` (`11:77`) & `Trace details / Light` (`11:607`)
4. `Traces library / Dark` (`11:152`) & `Traces library / Light` (`11:723`)
5. `Traces empty state / Dark` (`11:227`) & `Traces empty state / Light` (`11:838`)
