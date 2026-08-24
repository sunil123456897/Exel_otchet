# Specification: Complete Architecture Decoupling, Universal Pipeline, and UI Swiss Polish

## Problem Statement

Review findings identified remaining architectural and design debt:
1. `APP/ui/bridge.py` and `APP/ui/views/universal_mapper_view.py` pass 14 loose parameters across the UI-Bridge boundary instead of bundling into `TableSourceSpec`.
2. `UniversalMapperPipeline` lacks progress streaming via `WorkerEventQueue` / callback events during table ingestion and matching.
3. `universal_mapper_view.py` preview table lacks `text_align=ft.TextAlign.RIGHT` on currency and delta columns, violating Swiss Financial Typography standards.
4. `BackendBridge.get_suggested_reconciliation_files` directly iterates the filesystem instead of delegating file discovery to `DiscoveryService` (Feature Envy).
5. `PreFlightHealthChecker` contained duck-typing fallback which has been normalized to strict type-checked dispatch.

## Solution

1. **Bridge & View TableSourceSpec Refactoring (Ticket 21)**:
   - `BackendBridge.run_universal_reconciliation_task` takes `source_a: TableSourceSpec, source_b: TableSourceSpec, tolerance: str | float, output_path: Optional[Path]`.
   - `universal_mapper_view.py` constructs `TableSourceSpec` instances directly from form state and passes them to the bridge.

2. **Universal Mapper Pipeline Progress Streaming & Layering (Ticket 22)**:
   - `UniversalMapperPipeline` accepts `event_queue: Optional[WorkerEventQueue]` and emits `PipelineProgressEvent` during reading table A, reading table B, matching rows, and exporting results.

3. **Swiss Financial Typography & Discovery Service Delegation (Ticket 23)**:
   - Right-align numeric columns (`amt_a`, `amt_b`, `delta`) with `JetBrains Mono` monospace typography in `universal_mapper_view.py`.
   - Delegate `get_suggested_reconciliation_files` in `BackendBridge` to `DiscoveryService` / `PathResolver`.

## User Stories

1. As an operator comparing custom vendor tables, I want universal reconciliation to stream real-time progress to the status bar, so that I know exactly what stage the process is on.
2. As a user, I want numbers and rows in financial tables and preview cards to align cleanly to the right with tabular monospace digits, so that scanning long financial sheets causes zero eye strain.
3. As a developer, I want all boundaries to pass structured dataclasses (`TableSourceSpec`) instead of loose argument lists, so that the API contracts are robust and maintainable.

## Implementation Decisions

1. `TableSourceSpec`:
   - Contains `file_path`, `sheet_name`, `name_col`, `amt_col`, `id_col`, `date_col`.
2. `UniversalMapperPipeline`:
   - Runs table parsing, fuzzy matching cascade, and safe export via `excel_writer`.
   - Dispatches progress events to `WorkerEventQueue`.
3. `picker_helpers.py`:
   - Reusable `get_or_create_file_pickers(page, count=2)` helper for Flet pages.
4. `DiscoveryService`:
   - Provides candidate report lookup for reconciliation views.

## Testing Decisions

- Unit tests verify `UniversalMapperPipeline` progress events and table matching.
- Architecture tests assert 0 `openpyxl` and 0 `sqlite3` in pipeline modules.
- Strict mypy and ruff gates pass with zero errors.
- Full pytest suite (1135+ tests) remains 100% green.
