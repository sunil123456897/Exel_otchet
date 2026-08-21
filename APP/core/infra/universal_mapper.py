"""Universal Table Ingestion, Auto-Detection and Reconciliation Engine.

Enables matching ANY two tabular datasets (Excel / CSV) regardless of column naming.
Supports E-Commerce (Wildberries/Ozon vs 1C), Bank vs Accounting, Inventory vs Ledger.

Фасад декомпозированного движка (этап 2): реализация живёт в пакете
``core.infra.universal_mapping``, публичный API модуля не менялся.
"""

from __future__ import annotations

from core.infra.universal_mapping.engine import run_universal_reconciliation
from core.infra.universal_mapping.exporter import export_universal_reconciliation_to_excel
from core.infra.universal_mapping.model import (
    UniversalComparisonResult,
    UniversalRow,
    clean_str,
)
from core.infra.universal_mapping.table_io import (
    auto_detect_columns,
    inspect_table_headers,
    read_table_as_universal_rows,
)

__all__ = [
    "UniversalComparisonResult",
    "UniversalRow",
    "auto_detect_columns",
    "clean_str",
    "export_universal_reconciliation_to_excel",
    "inspect_table_headers",
    "read_table_as_universal_rows",
    "run_universal_reconciliation",
]
