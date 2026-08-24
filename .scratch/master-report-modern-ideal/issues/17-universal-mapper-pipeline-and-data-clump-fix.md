# 17: Universal Mapper Pipeline & Data Clump Elimination

**What to build:** Create `TableSourceSpec` dataclass and extract `UniversalMapperPipeline` in `APP/core/services/pipelines/universal_mapper_pipeline.py`. Refactor `BackendBridge` to dispatch universal mapping tasks through the new pipeline instead of directly importing infra algorithms in the UI bridge.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] `TableSourceSpec` dataclass created to encapsulate table source configurations.
- [x] `UniversalMapperPipeline` created and tested in `APP/core/services/pipelines/`.
- [x] `BackendBridge` delegates universal reconciliation to `UniversalMapperPipeline`.
- [x] Unit and pipeline tests pass 100% green.
