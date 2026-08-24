# 14: Runtime Bridge & Controller Pipeline Wiring

**What to build:** Wire `ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, and `SafeExportPipeline` into `BackendBridge` and `AppController`, dispatching work asynchronously with reactive event updates.

**Blocked by:** 13 (Pipeline Layering & Pure Token Sort Matching).

**Status:** ready-for-agent

- [x] `BackendBridge.run_consolidation` uses `ConsolidationPipeline` and `SafeExportPipeline`.
- [x] `BackendBridge.run_rsch_consolidation` uses `RschIngestionPipeline`.
- [x] `BackendBridge.run_reconciliation` uses `ReconciliationPipeline`.
- [x] UI integration tests verify reactive progress and completion flow.
