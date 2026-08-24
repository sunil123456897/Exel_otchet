# 09: Clean Architecture Pipeline Decoupling & Consolidation Pipeline

**What to build:** Refactor service pipelines (`SafeExportPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`) to ensure strict Clean Architecture layering (delegating raw SQL and file I/O to `core.infra`), extract `ConsolidationPipeline`, and use typed domain data structures with clean naming.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] `SafeExportPipeline` delegates workbook saving and replacement to infra helpers without direct openpyxl/os imports.
- [x] `RschIngestionPipeline` delegates SQL staging persistence to `StagingDataRepository`.
- [x] `ConsolidationPipeline` extracted into `APP/core/services/pipelines/consolidation_pipeline.py`.
- [x] `ReconciliationPipeline` uses typed domain classes and clean variable identifiers.
- [x] Layering boundary tests pass with 0 architecture violations.
