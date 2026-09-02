# 05: Deep RschEngine and ReconciliationEngine Consolidation

**What to build:** Deep domain engines for bank statement processing (RschEngine) and transaction discrepancy reconciliation (ReconciliationEngine), eliminating dormant pipelines and procedural wrappers.

**Blocked by:** 02: Unified 4-Tier Matching Cascade Engine, 03: Deep ExcelReportWriter Encapsulation, 04: Deep ConsolidationEngine and Shadow Pipeline Deletion

**Status:** completed

- [x] Construct `RschEngine` in `core.services.rsch_engine` exposing `process_statements(request: RschRequest) -> RschResult`.
- [x] Internally orchestrate multi-file reading via Calamine, date/account normalization, balance aggregation, and atomic export.
- [x] Construct `ReconciliationEngine` in `core.services.reconciliation_engine` exposing `reconcile(request: ReconciliationRequest) -> ReconciliationResult`.
- [x] Wire both engines to the unified `MatchingCascadeEngine` and `ExcelReportWriter`.
- [x] Route pipelines (`RschIngestionPipeline`, `ReconciliationPipeline`) and deprecate redundant procedural logic.
- [x] Simplify `AppController` delegation methods for RSCH and Reconciliation to single-line engine calls.
- [x] Verify that bank statement and reconciliation tests pass with zero regressions.
