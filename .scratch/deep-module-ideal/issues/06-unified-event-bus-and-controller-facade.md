# 06: Unified Event Bus and Controller Facade

**What to build:** A single, shared event bus connecting backend engines to UI state, establishing the application controller as the sole facade for all backend operations and turning BackendBridge into a pure ViewModel adapter without raw SQL or nested threading.

**Blocked by:** 04: Deep ConsolidationEngine and Shadow Pipeline Deletion, 05: Deep RschEngine and ReconciliationEngine Consolidation

**Status:** completed

- [x] Create a single instance of `WorkerEventQueue` in `Bootstrap` and inject it into `AppController` and all domain engines.
- [x] Remove duplicate `WorkerEventQueue` instantiation in `BackendBridge`.
- [x] Eliminate UI bypasses: move `execute_vacuum` (raw SQLite `VACUUM;`) and Universal Mapper task launching behind clean methods on `AppController`.
- [x] Standardize background worker execution: eliminate nested thread spawning (`bridge_operations` threading.Thread calling controller's `_start_thread`); manage worker threads strictly through `AppController`'s thread pool executor.
- [x] Ensure cancellation (`Esc`) cleanly propagates to all running engines via cooperative `cancel_event`.
- [x] Verify that UI progress indicators, toasts, and logs update smoothly across all views.
