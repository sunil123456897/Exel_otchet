# 0003. Threaded Worker and Event Queue for UI Responsiveness

## Context
Running disk-heavy and compute-intensive reconciliation workflows directly in the Flet UI execution thread leads to interface freezing, frame drops, and poor user responsiveness.

## Decision
Execute all pipeline operations in dedicated background worker threads that communicate with the Flet UI exclusively via thread-safe progress events (`PipelineProgressEvent`, `LogMessageEvent`, `StatusChangedEvent`).

## Why
This keeps the Swiss Financial Terminal UI responsive at 60 FPS, allows real-time progress indicators (0-100%, active file, row counters), and provides responsive cancellation.
