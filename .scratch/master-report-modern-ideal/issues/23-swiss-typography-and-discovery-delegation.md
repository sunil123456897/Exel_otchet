# 23: Swiss Financial Typography & Discovery Service Delegation

**What to build:**
Polish `universal_mapper_view.py` table preview columns with `text_align=ft.TextAlign.RIGHT` and JetBrains Mono monospace typography. Delegate `BackendBridge.get_suggested_reconciliation_files` to `DiscoveryService` to eliminate feature envy and raw filesystem scanning in UI bridge.

**Blocked by:** 22: Universal Mapper Pipeline Progress Streaming

**Status:** ready-for-agent

- [x] `universal_mapper_view.py` preview table formats numeric values with right alignment and monospace typography.
- [x] `BackendBridge.get_suggested_reconciliation_files` delegates report lookups to `DiscoveryService` / `PathResolver`.
- [x] Strict mypy, ruff checks, and all 1135+ tests pass 100% green.
