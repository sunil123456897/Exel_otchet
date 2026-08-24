# 0001. Clean Pipelines and Use-Cases Architecture

## Context
The legacy controller `app_controller.py` acted as a monolithic God-object managing UI bindings, data discovery, parsing, reconciliation, and file export in a single coupled class.

## Decision
Decompose domain workflows into isolated, single-responsibility pipelines (`ConsolidationPipeline`, `RschIngestionPipeline`, `ReconciliationPipeline`, `ExportPipeline`). The controller is reduced to a thin mediator that orchestrates use cases and emits status events.

## Why
This enables independent unit and integration testing without launching the full application or UI, eliminates hidden state coupling, and allows parallel execution of independent calculation stages.
