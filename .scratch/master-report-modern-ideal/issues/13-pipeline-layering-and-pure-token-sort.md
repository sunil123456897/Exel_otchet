# 13: Pipeline Layering & Pure Token Sort Matching

**What to build:** Refactor `RschIngestionPipeline` to delegate all database operations to `StagingDataRepository`/`SessionRepository` without raw SQL in the service layer, and simplify `ReconciliationPipeline` token sort ratio to pure mathematical similarity without artificial overrides.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] `RschIngestionPipeline` eliminates raw SQL execution, delegating storage to `StagingDataRepository`.
- [x] `ReconciliationPipeline` calculates pure token sort similarity without artificial `max(ratio, 88.0)` score overrides.
- [x] Unit tests for RSCH ingestion and 3-tier cascade pass 100% green.
