# 21: Bridge & View TableSourceSpec Refactoring

**What to build:**
Refactor `BackendBridge.run_universal_reconciliation_task` and `universal_mapper_view.py` to pass structured `TableSourceSpec` dataclass instances across the UI-Bridge boundary instead of unpacking 14 loose primitive parameters.

**Blocked by:** 17: Universal Mapper Pipeline & Data Clump Elimination

**Status:** ready-for-agent

- [x] `BackendBridge.run_universal_reconciliation_task` accepts `source_a: TableSourceSpec, source_b: TableSourceSpec, tolerance: str | float, output_path: Optional[Path]`.
- [x] `universal_mapper_view.py` constructs `TableSourceSpec` instances directly and passes them to `run_universal_reconciliation_task`.
- [x] Integration tests and mypy type checks pass cleanly.
