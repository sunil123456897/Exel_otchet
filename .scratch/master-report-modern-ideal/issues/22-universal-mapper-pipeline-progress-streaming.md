# 22: Universal Mapper Pipeline Progress Streaming

**What to build:**
Enable real-time progress reporting during universal table reconciliation by injecting `WorkerEventQueue` into `UniversalMapperPipeline` and emitting granular `PipelineProgressEvent` milestones (table reading, delta computation, Excel act formatting).

**Blocked by:** 21: Bridge & View TableSourceSpec Refactoring

**Status:** ready-for-agent

- [x] `UniversalMapperPipeline` accepts optional `event_queue: Optional[WorkerEventQueue]`.
- [x] Emits structured progress events with percentages and status labels during execution.
- [x] UI status bar receives and displays live progress during universal reconciliation.
- [x] All unit and pipeline tests pass 100% green.
