# 04: Deep ConsolidationEngine and Shadow Pipeline Deletion

**What to build:** A self-contained, deep consolidation engine that executes multi-curator financial consolidation through a single request/response interface, eliminating the 15-module procedural call chain, 9-parameter callback spaghetti, and dormant shadow pipelines.

**Blocked by:** 01: Canonical Normalization and Typed Domain Records, 02: Unified 4-Tier Matching Cascade Engine, 03: Deep ExcelReportWriter Encapsulation

**Status:** ready-for-agent

- [ ] Construct `ConsolidationEngine` in `core.services.consolidation_engine` exposing `consolidate(request: ConsolidationRequest, cancel_event: Optional[threading.Event]) -> ConsolidationResult`.
- [ ] Internally orchestrate curator file discovery, Calamine ingestion, row validation, financial rules execution, data loss audit tracking, and atomic Excel writing.
- [ ] Delete dormant `ConsolidationPipeline` in `core.services.pipelines.consolidation_pipeline`.
- [ ] Decommission procedural pass-through `ConsolidationService` and callback lambdas (`resolve_employees_fn`, `build_no_files_msg_fn`, `start_thread_fn`).
- [ ] Wire `AppController.run_consolidation` and `run_consolidation_month` directly to `ConsolidationEngine`.
- [ ] Verify 100% pass rate on all consolidation unit, integration, and golden Excel regression tests.
