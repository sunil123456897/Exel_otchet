# Specification: Master-Report Modern Ideal Architecture Hardening & Runtime Pipeline Integration

## Problem Statement

While domain pipelines and repositories have been built, the runtime controllers (`BackendBridge` and `AppController`) still dispatch work through legacy services rather than executing the new domain pipelines (`ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, `SafeExportPipeline`). Additionally, `RschIngestionPipeline` contains raw SQL queries violating Clean Architecture boundaries, fuzzy matching contains an unrequested score override, and architecture boundary test suites do not yet explicitly inspect `core.services.pipelines`.

## Solution

1. **Full Runtime Pipeline Integration**:
   - `BackendBridge` and `AppController` directly instantiate and orchestrate `ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, and `SafeExportPipeline`, publishing progress events reactively to the UI through `WorkerEventQueue`.
2. **Pure Infrastructure Layering in Ingestion**:
   - `RschIngestionPipeline` delegates all session and staging persistence strictly to `SessionRepository` and `StagingDataRepository`.
3. **Mathematically Pure Fuzzy Matching**:
   - Remove arbitrary substring score bumps (`max(ratio, 88.0)`), computing the genuine token sort ratio strictly $\ge 85.0\%$.
4. **Architecture Boundary AST Enforcement**:
   - Extend `tests/test_architecture_boundaries.py` to assert that `core.services.pipelines` contains zero `openpyxl` imports and zero raw `sqlite3` cursor executions.
5. **Swiss Financial Terminal Design Alignment**:
   - Use `AppTheme.LIGHT_SURFACE_VARIANT` and `AppTheme.DARK_SURFACE_VARIANT` for all data grid and table zebra striping.

## User Stories

1. As an operator running consolidation, I want `BackendBridge` to execute `ConsolidationPipeline` with reactive progress in the UI, so that I have instant visibility into large batch runs.
2. As an operator running RSCH ingestion, I want `RschIngestionPipeline` to stream records into SQLite via `StagingDataRepository`, so that database writes are thread-safe and non-blocking.
3. As an accountant reviewing reconciliation, I want fuzzy matching to use exact mathematical token similarity, so that counterparty matches are reliable and uninfluenced by artificial scoring heuristics.
4. As an engineer, I want automated AST boundary tests verifying that pipelines never leak raw I/O or SQL, so that architecture violations are caught immediately in CI.
5. As a user, I want the UI tables to use cohesive Swiss Financial design tokens, so that visual hierarchy is consistent across dark and light modes.

## Implementation Decisions

1. **Bridge Runtime Delegation**:
   - `BackendBridge.run_consolidation`: Executes `ConsolidationPipeline` and exports via `SafeExportPipeline`.
   - `BackendBridge.run_rsch_consolidation`: Executes `RschIngestionPipeline` streaming directly into `StagingDataRepository`.
   - `BackendBridge.run_reconciliation`: Executes `ReconciliationPipeline` and outputs structured discrepancy records.
2. **Repository Delegation in Ingestion**:
   - `StagingDataRepository` provides `save_parsed_rsch_rows(...)` and `SessionRepository` provides `ensure_session(...)`.
3. **AST Boundary Test Expansion**:
   - `tests/test_architecture_boundaries.py` validates `APP/core/services/pipelines/`.

## Testing Decisions

- Unit tests verify pure token sort ratio calculations.
- Integration tests verify `BackendBridge` dispatching work to pipelines and updating `AppState`.
- AST tests assert 0 `openpyxl` imports in `core/services/pipelines/`.
- Golden tests pass 100% (55/55).

## Out of Scope

- Multi-tenant cloud SaaS deployment.
- Arbitrary in-grid formula evaluation engine in desktop GUI.
- Direct external bank API integrations.
