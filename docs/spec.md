# Specification: Complete Architecture Decoupling, Universal Pipeline, and UI Swiss Polish

## Problem Statement

Review findings identified remaining architectural and design debt:
1. `APP/ui/bridge.py` directly executes universal table mapper algorithms and Excel file I/O instead of orchestrating via a dedicated service pipeline.
2. File picker lookup logic is duplicated across 4 UI views (`reconciliation_view`, `rsch_view`, `universal_mapper_view`, `employees_view`).
3. Financial tables in `reconciliation_view.py` lack `numeric=True` alignment and zebra background styling tokens.
4. Universal reconciliation parameters suffer from data clumps across 12 loose arguments.
5. `PreFlightHealthChecker` contains duck-typing probing instead of clean typed dispatch.

## Solution

1. **Universal Mapper Pipeline (`UniversalMapperPipeline`)**:
   - Extract `UniversalMapperPipeline` in `APP/core/services/pipelines/universal_mapper_pipeline.py` with a structured `TableSourceSpec` dataclass.
   - `BackendBridge` delegates universal reconciliation tasks cleanly to `UniversalMapperPipeline`.
2. **FilePicker Service Deduplication**:
   - Implement `get_or_create_pickers(page, count=2)` in `APP/ui/components/picker_helpers.py` and consume across all 4 views.
3. **Swiss Financial Table Polish**:
   - Apply `numeric=True` on financial amount columns and zebra striping with `AppTheme.LIGHT_SURFACE_VARIANT` / `AppTheme.DARK_SURFACE_VARIANT` in `reconciliation_view.py`.
4. **Clean Preflight Connection Resolver**:
   - Refactor `PreFlightHealthChecker._get_connection()` to strictly resolve connections through typed interfaces.

## User Stories

1. As an operator comparing custom vendor tables, I want universal reconciliation to run through a pipeline with clean progress reporting, so that the UI remains fast and responsive.
2. As a user, I want numbers and rows in financial tables to align cleanly with tabular monospace digits and zebra backgrounds, so that scanning long financial sheets causes zero eye strain.
3. As a developer, I want all views to share a single tested picker provider helper, so that file picker initialization is bug-free and DRY.

## Implementation Decisions

1. `TableSourceSpec`:
   - Contains `file_path`, `sheet_name`, `name_col`, `amt_col`, `id_col`, `date_col`.
2. `UniversalMapperPipeline`:
   - Runs table parsing, fuzzy matching cascade, and safe export via `excel_writer`.
3. `picker_helpers.py`:
   - Reusable `get_or_create_file_pickers(page, count=2)` helper for Flet pages.

## Testing Decisions

- Unit tests verify `UniversalMapperPipeline` with sample tables.
- Integration tests verify `get_or_create_file_pickers` with mocked and real Flet pages.
- Strict mypy and ruff gates pass with zero errors.
- Full pytest suite (1120+ tests) remains 100% green.
