# Master-Report Design System (`DESIGN.md`)

> **Style Definition**: Swiss Financial Terminal / Precision Modernism  
> **Runtime**: Flet `0.86.5` (Flutter / CanvasKit desktop & web client)  
> **Target Audience**: Accountants, Auditors, Financial Controllers, Operations Managers  
> **Core Objective**: Zero eye fatigue, AA+ legibility in both themes, tabular numeric precision, zero decorative noise, and instant keyboard-first operator flow.

---

## 1. Design Philosophy & Principles

1. **Information Density with Breath (Air)**:
   Tables and workspace cards fit compact financial ledgers cleanly using crisp `1px` hairline borders, tonal layer separation (`canvas` → `rail_bg` → `surface` → `surface_alt`), and disciplined `8px`–`16px` spacing—never cramped and never bloated by decorative filler cards.
2. **Tabular Number Alignment**:
   All currency figures, row counts, telemetry metrics, file sizes, paths, and log streams use monospaced tabular figures (`Consolas`) so decimals and columns align vertically.
3. **Zero Emoji / Strict Iconographic Discipline**:
   No Unicode emojis in headers, buttons, dropdowns, presets, or status pills. Every semantic cue uses a crisp Flutter Material Icon paired with restrained color tokens.
4. **Semantic Calmness (Muted Accounting Palettes)**:
   Status colors (`Success`, `Warning`, `Error`, `Info`) use muted high-contrast pill fills with legible foreground ink—never full-screen neon banners.
5. **Dual-Theme Instant Fidelity (No Animation Lag)**:
   `AppTheme.apply_to_page()` sets explicit `page.theme`, `page.dark_theme`, `page.theme_mode`, and `ft.AnimationStyle.no_animation()`, plus explicit theme component configs (`text_theme`, `data_table_theme`, `navigation_rail_theme`, `segmented_button_theme`, `dropdown_theme`, `chip_theme`, `dialog_theme`, `scrollbar_theme`, `outlined_button_theme`, `text_button_theme`). Controls apply explicit foreground & border tokens via `AppTheme.field_style()` and `AppTheme.dropdown_style()` so Frame 0 startup and live `Ctrl+T` switching never lag behind Material inheritance.
6. **Keyboard-First & Safe Workflows**:
   Global `Ctrl+K` Command Palette (`show_command_palette`), `Ctrl+1..8` tab switching, `Ctrl+Enter` contextual execution, `Alt+Left/Right` date stepping, `F5`/`Ctrl+R` rescan, `F1` shortcut sheet, `Esc` task cancellation, focus-preserving in-place search/filter updates, modal confirmations (`confirm_dialog`) before destructive deletes, and inline validation on settings.

---

## 2. Color System & Semantic Token Helpers (`APP/ui/theme.py`)

| Token / Helper | Light Theme (`dark_mode=False`) | Dark Theme (`dark_mode=True`) | Role |
|---|---|---|---|
| `AppTheme.canvas(dark)` | `#F8FAFC` | `#0B0F19` | Primary workspace canvas |
| `AppTheme.rail_bg(dark)` | `#F1F5F9` | `#0F1524` | Tonal navigation rail, empty dropzones, log terminal surface |
| `AppTheme.surface(dark)` | `#FFFFFF` | `#111827` | Cards, top bar, status bar, metric chips, modals |
| `AppTheme.surface_alt(dark)` | `#F1F5F9` | `#1E293B` | Zebra table odd rows, source file items, hover surfaces |
| `AppTheme.border(dark)` | `#E2E8F0` | `#1E293B` | 1px card and container hairlines |
| `AppTheme.input_border(dark)` | `#CBD5E1` | `#334155` | Interactive `TextField` / `Dropdown` / `OutlinedButton` outlines |
| `AppTheme.divider(dark)` | `#E2E8F0` | `#1E293B` | 1px structural dividers |
| `AppTheme.text(dark)` | `#0F172A` | `#F8FAFC` | Primary high-contrast body & header ink |
| `AppTheme.muted(dark)` | `#475569` | `#94A3B8` | WCAG AA secondary subtitles, captions, input labels |
| `AppTheme.PRIMARY` | `#3B82F6` (hover `#2563EB`) | `#3B82F6` | Primary CTAs, active nav indicator, focused input borders |

### Semantic Status Badges (`status_badge()`)
| Status | Purpose | Light BG / Ink | Dark BG / Ink | Icon |
|---|---|---|---|---|
| `success` / `verified` / `ok` | Сопоставлено / готов / успешен | `#DCFCE7` / `#166534` | `#064E3B` / `#A7F3D0` | `CHECK_CIRCLE_OUTLINE` |
| `warning` / `review` | Не совпало имя / нет файлов / проверить | `#FEF9C3` / `#854D0E` | `#78350F` / `#FDE68A` | `HELP_OUTLINE` |
| `error` / `mismatch` / `failed` | Отсутствует / ошибка / расхождение | `#FEE2E2` / `#991B1B` | `#7F1D1D` / `#FECACA` | `ERROR_OUTLINE` |
| `info` | Счётчики / служебные теги | `#E0F2FE` / `#0369A1` | `#1E3A8A` / `#BFDBFE` | `INFO_OUTLINE` |

### Hotkey Badges (`hotkey_badge()`)
- Default (neutral/header/table): `#3B82F6` text, 10% primary fill, 22% primary border.
- Primary CTA (`on_primary=True`): `#FFFFFF` bold text, 20% white overlay fill, 35% white border so hotkey chips stay sharp on `#3B82F6` buttons.

---

## 3. Typography Hierarchy

- **UI Sans Font** (`SANS_FONT`): `Segoe UI`
- **Tabular Monospace Font** (`MONO_FONT`): `Consolas`

| Role | Size | Weight | Font | Usage |
|---|---|---|---|---|
| View Header (`page_header`) | `20px` | Bold | Sans | Workspace page titles (no decorative eyebrow kickers) |
| Card Title (`card_container`) | `14px` | SemiBold (`W_600`) | Sans | Section & modal headers |
| Body / Inputs / Buttons | `13px` | Regular / Medium | Sans | Inputs, dropdowns, buttons, table text |
| Table Numbers / Paths / Inline KPIs | `12px–13px` | Medium / Bold | Monospace | Sums, row counts, telemetry values, logs |
| Captions / Legend / Hints | `11px` | Regular | Sans / Mono | Subtitles, legends, hotkeys (`10px` bold) |

---

## 4. Layout Shell & Shared Primitives (`APP/ui/components/`)

1. **Application Chrome (`app.py`, `header.py`, `sidebar.py`, `status_bar.py`)**:
   - **Header (52px)**: Brand mark + version pill + active section breadcrumb (`NAV_SECTIONS`), clickable `Команды Ctrl+K` command pill, drive connection dots (`Q:`, `Z:`), theme toggle (`Ctrl+T`), shortcut sheet (`F1`).
   - **Responsive NavigationRail**: Extended (`min_extended_width=196`, `label_type=NONE`) when live viewport/resize event width `>= 980px`; compact (`min_width=80`, `label_type=ALL`) below `980px` on `page.on_resize` to satisfy Flutter's `NavigationRail` invariant.
   - **Single Scroll Owner**: Each view owns its outer `ft.Column(..., scroll=ft.ScrollMode.AUTO)` cleanly inside the shell container without placing unbounded `expand=True` flex children inside scrollable columns (e.g. `diagnostics_view` log terminal uses bounded `height=260`).
   - **Status Bar**: Live `XX% • MM:SS` elapsed duration readout + `3px` progress bar during background work; monospace last-output badge + green `Открыть в Excel` + folder button on completion.
2. **Command Palette (`command_palette.py`) & Shortcut Guard (`shortcuts.py`)**:
   - `show_command_palette()` provides a full-width (`540px`) instant-filtered modal covering all 8 tabs, quick dates, F5 rescan, active tab execution (`Ctrl+Enter` across tabs `0..3` via shared `trigger_active_tab_action`, including inverted-period validation), theme toggle, shortcut sheet, and opening the most recent output report.
3. **Reusable Primitives (`primitives.py`)**:
   - `page_header`, `primary_button`, `secondary_button`, `inline_metric`, `empty_state`, `confirm_dialog`, `close_dialog`.
   - `inline_metric` replaces heavyweight fake KPI stat boxes on operational views while preserving `stat_card` in `theme.py` for summary tiles.

---

## 5. Ergonomics & Flutter Safety Guardrails

- **No `expand=True` inside `Row(..., wrap=True)`**: Flutter forbids `Expanded` inside `Wrap` (triggers release `ErrorWidget`). Any stretchable input row (`employees_view` add form, single-line toolbars) uses a standard flex `ft.Row` without `wrap=True`.
- **In-Place Filtering (Focus Preservation)**: Search and status-chip filters in Consolidation, Reconciliation, Employees, and Diagnostics update child container controls directly via `page.update()` without invoking full-tree `state.notify()` rebuilds on every keystroke.
- **Paginated Ledgers & Modals**: Reconciliation results paginate via `paginated_grid` (25 rows/page + `ft.Chip(..., on_select=...)` filter chips + substring search); Employees and Aliases gate destructive deletions behind `confirm_dialog`; Settings provides native `FilePicker` file/directory browsing and rejects invalid backup depth (`1..100`) or non-`A-Z` drive letters inline before persisting.
- **Universal Mapper Presets (`universal_mapper_view.py`)**: Marketplace/Bank scenarios (`Wildberries vs 1С`, `Ozon vs 1С`, `Банковская выписка`, `Автоопределение`) apply explicit tolerance defaults (`1.00` / `0.00`) and keyword-driven column auto-mapping onto loaded table headers.
