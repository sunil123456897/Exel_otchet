# Master-Report Design System (`DESIGN.md`)

> **Style Definition**: Graphite & Archival Stone Ledger (Swiss Financial Terminal / Anti-Slop Precision)  
> **Runtime**: Flet `0.86.5` (Flutter / CanvasKit desktop & web client)  
> **Target Audience**: Accountants, Auditors, Financial Controllers, Operations Managers  
> **Core Objective**: Calm editorial contrast in both themes, tabular numeric precision, zero decorative AI-dashboard tropes, and instant keyboard-first operator flow.

---

## 1. Design Philosophy & Anti-Slop Discipline

1. **Tonal Neutral Surfaces (Zero Blue-Slate Mud, Zero Sterile White Glare)**:
   Dark mode uses machined neutral graphite (`#111214` → `#0C0D0F` → `#181A1E` → `#202329`); light mode uses archival warm stone (`#F6F5F1` → `#ECEAE3` → `#FCFBF9` → `#F1EFE9`). Cobalt `#3B82F6` is strictly reserved for the single primary CTA per view, active focus outlines, and explicit interactive selections.
2. **Flat Surface Architecture (`depth <= 1`, Zero Card-in-Card Cages)**:
   Cards sit directly on the workspace canvas with a crisp `1px` hairline border (`border_radius=8`, `padding=18`, `CrossAxisAlignment.STRETCH`). Inner list rows (`list_row_item`) use single bottom hairlines and alternating surface tints instead of nested boxed tiles; card headers use plain muted outline icons (`15px`) instead of decorative tinted square icon boxes.
3. **Unboxed Typographic Telemetry (`metric_strip`)**:
   Operational views surface essential counters directly in `page_header(..., meta=...)` using hairline-separated tabular monospace readouts rather than rows of floating half-empty KPI boxes. Empty states (`Таблицы` before a run) hide result metrics completely.
4. **Quiet Chrome & Single Dominant Action**:
   Top header drive states (`Q:`, `Z:`), footer `SQLite WAL`, and last output filenames render as crisp unboxed indicators (dot + monospace label). Secondary footer actions (`Открыть в Excel`) use restrained outlined buttons rather than solid color blocks competing with the primary workspace CTA.
5. **Dual-Theme Instant Fidelity (No Animation Lag)**:
   `AppTheme.apply_to_page()` sets explicit `page.theme`, `page.dark_theme`, `page.theme_mode`, and `ft.AnimationStyle.no_animation()`, plus explicit sub-themes (`text_theme`, `data_table_theme`, `navigation_rail_theme`, `segmented_button_theme`, `dropdown_theme`, `chip_theme`, `dialog_theme`, `scrollbar_theme`, `outlined_button_theme`, `text_button_theme`). Controls apply explicit foreground & border tokens via `AppTheme.field_style()` and `AppTheme.dropdown_style()`.
6. **Keyboard-First & Safe Workflows**:
   Global `Ctrl+K` Command Palette (`show_command_palette`), `Ctrl+1..8` tab switching, `Ctrl+Enter` contextual execution (`trigger_active_tab_action` with period validation), `Alt+Left/Right` date stepping, `F5`/`Ctrl+R` rescan, `F1` shortcut sheet, `Esc` task cancellation, focus-preserving in-place filtering, `confirm_dialog` before destructive deletes, and inline validation on settings.

---

## 2. Color System & Semantic Token Helpers (`APP/ui/theme.py`)

| Token / Helper | Light Archival Stone (`dark_mode=False`) | Dark Machined Graphite (`dark_mode=True`) | Role |
|---|---|---|---|
| `AppTheme.canvas(dark)` | `#F6F5F1` | `#111214` | Primary workspace canvas |
| `AppTheme.rail_bg(dark)` | `#ECEAE3` | `#0C0D0F` | Tonal navigation rail, empty states, log terminal well |
| `AppTheme.surface(dark)` | `#FCFBF9` | `#181A1E` | Cards, top bar, status bar, modals |
| `AppTheme.surface_alt(dark)` | `#F1EFE9` | `#202329` | Zebra table odd rows, alternating hairline rows, command trigger |
| `AppTheme.border(dark)` | `#DFDCD3` | `#272A31` | 1px card and structural container hairlines |
| `AppTheme.input_border(dark)` | `#C9C4B8` | `#353944` | Interactive `TextField` / `Dropdown` / `OutlinedButton` / unselected `Chip` outlines |
| `AppTheme.divider(dark)` | `#E5E2D9` | `#23262C` | 1px internal row & shell dividers |
| `AppTheme.text(dark)` | `#18181B` | `#F3F4F6` | Primary high-contrast body & header ink |
| `AppTheme.muted(dark)` | `#57534E` | `#9CA3AF` | WCAG AA secondary subtitles, captions, muted icons |
| `AppTheme.PRIMARY` | `#3B82F6` (hover `#2563EB`) | `#3B82F6` | Single primary CTA per view, focus rings, active filter chips |

### Semantic Status Badges (`status_badge()`)
| Status | Purpose | Light BG / Ink | Dark BG / Ink | Icon |
|---|---|---|---|---|
| `success` / `verified` / `ok` | Сопоставлено / готов / успешен | `#E7F6EE` / `#166534` | `#0D3326` / `#6EE7B7` | `CHECK_CIRCLE_OUTLINE` |
| `warning` / `review` | Не совпало имя / нет файлов / проверить | `#FEF6DC` / `#854D0E` | `#3B270B` / `#FCD34D` | `HELP_OUTLINE` |
| `error` / `mismatch` / `failed` | Отсутствует / ошибка / расхождение | `#FDEAEA` / `#991B1B` | `#3F151B` / `#FDA4AF` | `ERROR_OUTLINE` |
| `info` | Служебные теги / синонимы | `#E6F2FC` / `#0369A1` | `#1E3A8A` / `#BFDBFE` | `INFO_OUTLINE` |

### Interactive Filter Chips & Hotkey Badges
- **Filter Chips (`reconciliation_components.py`)**: Persistent `ft.Chip(..., on_select=...)` instances updated in-place with live status counts (`Все (N)`, `Точные (N)`, `Синонимы (N)`, `Нечеткие (N)`, `Не сопоставлено (N)`). Active chips use opaque AAA-contrast fills (`#1E2D45` / `#F3F4F6` dark; `#E3ECFA` / `#1D4ED8` light) and explicit `1px` `#3B82F6` borders.
- **Hotkey Badges (`hotkey_badge()`)**: Reserved strictly for actual keyboard shortcuts (`Ctrl+K`, `Ctrl+Enter`, `Ctrl+1..8`, `F1`, `F5`), never for version numbers or passive labels.

---

## 3. Typography Hierarchy

- **UI Sans Font** (`SANS_FONT`): `Segoe UI` (single native font name, never CSS comma lists)
- **Tabular Monospace Font** (`MONO_FONT`): `Consolas`

| Role | Size | Weight | Font | Usage |
|---|---|---|---|---|
| View Header (`page_header`) | `22px` | Bold | Sans | Workspace page titles (`1.69×` contrast over `13px` body) |
| Card Title (`card_container`) | `14px` | SemiBold (`W_600`) | Sans | Section & modal headers with plain muted `15px` icon |
| Body / Inputs / Buttons | `13px` | Regular / Medium | Sans | Inputs, dropdowns, buttons, table text |
| Table Numbers / Paths / `metric_strip` | `12px–13px` | Medium / SemiBold | Monospace | Sums, row counts, telemetry readouts, file paths, logs |
| Captions / Legends / Hints | `11px–12px` | Regular | Sans / Mono | Subtitles, unboxed dot legends, hotkeys (`10px` bold) |

---

## 4. Layout Shell & Shared Primitives (`APP/ui/components/`)

1. **Application Chrome (`app.py`, `header.py`, `sidebar.py`, `status_bar.py`)**:
   - **Header**: Geometric brand mark (`GRID_VIEW_ROUNDED`), plain muted monospace version, `/` section breadcrumb, tactile `Команды Ctrl+K` pill, unboxed `Q:`/`Z:` drive dots, theme toggle (`Ctrl+T`), shortcut sheet (`F1`).
   - **Responsive NavigationRail**: Extended (`min_extended_width=196`, `label_type=NONE`, restrained 10% indicator) when viewport width `>= 980px`; compact (`min_width=80`, `label_type=ALL`) below `980px` on `page.on_resize`.
   - **Dedicated Scrollbar Gutter (`_with_scrollbar_gutter`)**: Workspace `content_area` uses symmetric margins (`left=28, right=14` outside + `right=14` inner gutter) so the vertical scrollbar never overlaps card right borders and `page_header` telemetry aligns pixel-for-pixel with card edges.
   - **Status Bar**: Unboxed `SQLite WAL` indicator + `14px` hairline divider + live operation status (`XX% • MM:SS` and `3px` progress bar when busy); monospace last output name + restrained outlined `Открыть в Excel` + folder trigger when idle.
2. **Command Palette (`command_palette.py`)**:
   - `540px` modal with instant filtering across all 8 tabs, quick dates, rescan, active tab execution, theme toggle, shortcut sheet, and last output file; rows separated by bottom hairlines without 4-sided cages.
3. **Reusable Primitives (`primitives.py`)**:
   - `page_header`, `metric_strip`, `list_row_item`, `primary_button`, `secondary_button`, `empty_state`, `confirm_dialog`, `close_dialog`.

---

## 5. Ergonomics & Flutter Safety Guardrails

- **No `expand=True` inside `Row(..., wrap=True)`**: Enforced structurally in `tests/ui/test_ui_ergonomics.py` to prevent Flutter release `ParentDataWidget` `ErrorWidget`.
- **Single Scroll Owner & Full-Width Tables**: Every view owns its outer `ft.Column(..., scroll=ft.ScrollMode.AUTO)` with zero unbounded `expand=True` children inside scroll containers (`diagnostics_view` log terminal uses bounded `height=260`). `card_container` and table cards use `CrossAxisAlignment.STRETCH` so `DataTable` ledgers fill card width cleanly.
- **In-Place Filtering & Safe Flows**: Search and chip filters update child controls in-place without destroying focus; destructive actions (`employees_view`, `aliases_view`) require `confirm_dialog`; `settings_view` validates backup depth (`1..100`) and drive letters (`A-Z`) inline before saving.
