# Specification: Complete Architecture Decoupling, UI Polish, Status Badges & Settings Encapsulation

## Problem Statement

Review findings identified remaining architectural and design debt:
1. `reconciliation_view.py` maps `FUZZY` (ambiguous) matches to `"success"` (green) instead of `"warning"` (amber/yellow), and lacks an aggregated status breakdown card (Exact, Alias, Fuzzy, Unmapped).
2. Status bar lacks a dedicated SQLite database health badge (Database OK / degraded) from preflight diagnostics.
3. `settings_view.py` and `reconciliation_view.py` violate the Law of Demeter by directly reading and modifying nested `bridge.cfg_ctl.config` structures.
4. Hardcoded `color="#ffffff"` string literals exist across multiple views instead of `AppTheme` / `ft.Colors.WHITE`, and `universal_mapper_view.py` duplicates file picker handler logic.

## Solution

1. **Reconciliation Status Badge Mapping & Audit Breakdown (Ticket 24)**:
   - Map `FUZZY` matches to `"warning"` badge type with amber background and clear tooltip.
   - Add aggregated KPI statistics breakdown in `reconciliation_view.py` (Exact, Alias, Fuzzy, Unmapped).

2. **Database Health Badge in Status Bar (Ticket 25)**:
   - Add SQLite WAL status indicator pill in `status_bar.py` reading from `state.preflight_report.database`.

3. **Settings Encapsulation & Law of Demeter (Ticket 26)**:
   - Introduce `BackendBridge.get_paths_config()` and `BackendBridge.save_settings(settings: dict)` to encapsulate configuration mutations.

4. **Swiss Design Token Cleanup & File Picker Deduplication (Ticket 27)**:
   - Replace all raw `color="#ffffff"` literals with `ft.Colors.WHITE` / `AppTheme.TEXT_MAIN`.
   - Extract unified `_pick_file_async` routine in `universal_mapper_view.py`.

## User Stories

1. As an accountant reviewing discrepancy reports, I want ambiguous fuzzy matches to be visually distinct in amber/yellow (`Warning`), so that I can quickly verify them before exporting.
2. As a user, I want the status bar to show the health of the local SQLite database, so that I have immediate confidence that the data store is operational.
3. As a developer, I want UI views to interact with backend configuration through clean bridge methods, so that internal config dictionary structures are not leaked to the UI layer.

## Implementation Decisions

1. `status_badge` in `reconciliation_view.py`:
   - `EXACT` -> `"success"`
   - `ALIAS` -> `"info"`
   - `FUZZY` -> `"warning"`
   - `UNMAPPED` / `MISMATCH` / `ERROR` -> `"error"`
2. `status_bar.py`:
   - SQLite status pill with icon and state from `AppState.preflight_report`.
3. `bridge.py`:
   - `get_paths_config()`, `get_backup_config()`, `get_network_config()`, `save_app_settings(dict)`.

## Testing Decisions

- Unit tests verify reconciliation badge categorization.
- UI tests verify status bar database indicator rendering.
- Strict mypy, ruff checks, and all 1135+ tests pass 100% green.
