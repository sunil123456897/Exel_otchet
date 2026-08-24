# 19: Financial Table Typography & Zebra Polish

**What to build:** Update financial data tables in `reconciliation_view.py` and other views to set `numeric=True` on amount columns, use JetBrains Mono / tabular typography, and apply zebra striping tokens (`AppTheme.LIGHT_SURFACE_VARIANT` / `AppTheme.DARK_SURFACE_VARIANT`).

**Blocked by:** None.

**Status:** ready-for-agent

- [x] `numeric=True` applied to amount `DataColumn` in `reconciliation_view.py`.
- [x] Zebra striping applied to `reconciliation_view.py` results table.
- [x] UI appearance tested and verified across light and dark modes.
