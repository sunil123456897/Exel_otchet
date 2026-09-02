"""Reconciliation report package — decomposed from reconciliation_report.py.

Layout:
    _types.py   — data classes (MasterReconciliationRow, RschReconciliationRow, ReconciliationRow)
    _utils.py   — pure utility functions, constants, matching text helpers
    _resolve.py — date/sheet resolution, executor/customer matching
    _collect.py — reading from Excel: _collect_master_rows, _collect_rsch_rows
    _build.py   — writing to Excel: _build_workbook, build_reconciliation_report, build_combined
"""

from ._types import (
    MasterReconciliationRow,
    RschReconciliationRow,
    ReconciliationRow,
)
from ._utils import _row_id

from ._build import (
    build_reconciliation_report,
    build_combined_reconciliation_report,
)
from ._cascade_adapter import (
    master_rows_to_candidates,
    reconcile_rows_via_cascade,
    rsch_rows_to_candidates,
)

__all__ = [
    "MasterReconciliationRow",
    "RschReconciliationRow",
    "ReconciliationRow",
    "_row_id",
    "build_reconciliation_report",
    "build_combined_reconciliation_report",
    "master_rows_to_candidates",
    "rsch_rows_to_candidates",
    "reconcile_rows_via_cascade",
]
