# Master-Report Design System (DESIGN.md)

> **Style Definition**: Swiss Financial Terminal / Precision Modernism  
> **Target Audience**: Accountants, Auditors, Financial Controllers, Operations Managers  
> **Core Objective**: Zero eye fatigue, maximum data legibility, mathematical precision, unmistakable status clarity.

---

## 1. Design Philosophy & Principles

1. **Information Density with Breath (Air)**:
   Tables and forms must be compact enough to fit 15–20 rows without scrolling, yet never feel cramped. We use hairline borders (`1px`) and precise padding (`8px - 12px`) rather than bulky visual dividers.
2. **Tabular Number Alignment**:
   All financial numbers, currency amounts, percentages, and dates must use monospaced tabular figures (`JetBrains Mono` / `Consolas`). Decimal points must align vertically so the eye can scan millions and pennies instantaneously.
3. **Semantic Calmness (No Neon Alarms)**:
   Color is used strictly for state communication (Success, Warning, Error, Info). Status pills use muted, high-contrast pastel backgrounds with deep foreground text to avoid eye strain during 10-hour workdays.
4. **Instant Keyboard Flow**:
   Every primary action has a visible hotkey chip (`Ctrl+Enter`, `Ctrl+T`, `F5`, `Esc`). The UI respects keyboard-first desktop workflows.

---

## 2. Color System & Tokens

### 2.1 Light Theme (Swiss Terminal Light — Default)
- **App Background**: `#F8FAFC` (Slate 50 — soft ice gray, eliminates glare)
- **Surface / Card Background**: `#FFFFFF` (Pure white for cards and tables)
- **Surface Variant / Zebra Stripe**: `#F1F5F9` (Slate 100 — subtle row shading)
- **Primary Text**: `#0F172A` (Slate 900 — crisp ink black, maximum readability)
- **Muted / Annotation Text**: `#64748B` (Slate 500 — secondary metadata)
- **Hairline Border / Outlines**: `#E2E8F0` (Slate 200 — 1px subtle structure)
- **Primary Accent**: `#3B82F6` (Royal Blue 500 / Hover `#2563EB`)

### 2.2 Dark Theme (Deep Charcoal Focus)
- **App Background**: `#0B0F19` (Dark Slate 950 — zero blue glare)
- **Surface / Card Background**: `#111827` (Gray 900)
- **Surface Variant / Zebra Stripe**: `#1E293B` (Slate 800)
- **Primary Text**: `#F8FAFC` (Slate 50 crisp typography)
- **Muted Text**: `#94A3B8` (Slate 400)
- **Hairline Border**: `#1F2937` (Gray 800)

### 2.3 Semantic Accounting Status Badges
| Status | Purpose | Light BG | Light Text | Dark BG | Dark Text | Icon |
|---|---|---|---|---|---|---|
| **Success / Verified** | 100% сопоставлено / готово | `#DCFCE7` | `#166534` | `#064E3B` | `#A7F3D0` | `check_circle` |
| **Warning / Review** | Не совпало имя / проверить | `#FEF9C3` | `#854D0E` | `#78350F` | `#FDE68A` | `help_outline` |
| **Error / Mismatch** | Нет в отчете / ошибка формулы | `#FEE2E2` | `#991B1B` | `#7F1D1D` | `#FECACA` | `error_outline` |
| **Info / Context** | Служебные метки / диски | `#E0F2FE` | `#0369A1` | `#1E3A8A` | `#BFDBFE` | `info_outline` |

---

## 3. Typography Hierarchy

- **UI Sans Font**: `Inter`, `Segoe UI`, `system-ui`, `sans-serif`
- **Numbers / Code Font**: `JetBrains Mono`, `Consolas`, `monospace`

| Level | Size | Weight | Line Height | Font Family | Usage |
|---|---|---|---|---|---|
| **App Title** | `16px` | Bold (`700`) | `20px` | Sans | Top header brand title |
| **Section Header** | `14px` | SemiBold (`600`) | `18px` | Sans | Card titles, modal headers |
| **Body / Labels** | `13px` | Regular (`400` / `500`) | `16px` | Sans | Form inputs, table text, buttons |
| **Table Numbers** | `12px - 13px` | Medium / Bold (`600`) | `16px` | Monospace | Financial sums, row counts, KPIs |
| **Caption / Hints** | `11px` | Regular (`400`) | `14px` | Sans | Subtitles, path previews, hotkeys |
| **KPI Values** | `22px` | Bold (`700`) | `26px` | Monospace | Top metric summary tiles |

---

## 4. Spacing, Radii & Grid

### 4.1 Spacing Scale (8px Grid)
- `4px` — Micro gaps inside chips, badges, and icon buttons.
- `8px` — Standard gutter between related controls (buttons in a row, inputs).
- `12px` — Gap between major cards and layout columns.
- `16px` — Card internal padding and page horizontal gutters.

### 4.2 Border Radii
- **Badges & Hotkey Chips**: `4px` – `6px` (crisp, not circular bubbles)
- **Buttons & Inputs**: `6px`
- **Cards & Modal Windows**: `8px` – `10px`
- **Avatars & Pulsing Status**: `50%`

---

## 5. UI Component Patterns

### 5.1 Financial Data Tables
- **Row Height**: `36px` compact, `40px` max.
- **Zebra Striping**: Even rows transparent, Odd rows `#F1F5F9` (Light) / `#1E293B` (Dark).
- **Alignment Rules**:
  - Text, Names, Curators → **Left-aligned**.
  - Sums, Debits, Credits, Balances → **Right-aligned (Monospace)**.
  - Dates, File Counts, Status Badges → **Centered**.

### 5.2 Top KPI Strip
- Displayed at the top of every workspace view.
- 3–4 metric cards presenting immediate operational context (e.g. *Сотрудников*, *Файлы найдены*, *Объем данных*, *Целевая дата*).

### 5.3 Keyboard Shortcut Chips
- Represented as crisp bordered pills (e.g. `[Ctrl+Enter]`, `[F1]`, `[Esc]`).
- Placed directly inside action buttons to reinforce keyboard shortcuts.

---

## 6. Do's and Don'ts

### DO:
- ✅ Keep financial tables crisp with hairline borders and alternating row colors.
- ✅ Always use monospace tabular fonts for quantities, prices, and amounts.
- ✅ Use soft pastel status badges with high contrast text.
- ✅ Provide instant keyboard shortcuts and clear visual progress bars.

### DON'T:
- ❌ Do not use neon red or full-screen red warning banners that cause panic.
- ❌ Do not use oversized 24px rounded corners or cartoonish 3D icons.
- ❌ Do not use slow bouncing animations that delay financial workflow.
- ❌ Do not use proportional fonts where digits have variable widths.
