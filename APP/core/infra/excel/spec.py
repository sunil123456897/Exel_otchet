"""Domain specifications and contracts for Excel report generation.

Callers construct and pass high-level typed specifications (ReportSheetSpec,
ReportCell, ExportOptions) without any openpyxl imports or cell coordinate arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional, Sequence


class CellStyleKind(str, Enum):
    """Semantic cell styles supported by the Swiss Financial styling engine."""

    DEFAULT = "DEFAULT"
    HEADER = "HEADER"
    CURRENCY = "CURRENCY"
    NUMBER = "NUMBER"
    PERCENT = "PERCENT"
    STATUS_MATCHED = "STATUS_MATCHED"
    STATUS_DISCREPANCY = "STATUS_DISCREPANCY"
    STATUS_UNMATCHED = "STATUS_UNMATCHED"
    BOLD_TOTAL = "BOLD_TOTAL"


@dataclass(frozen=True)
class ReportCell:
    """A typed cell in a report sheet with optional styling and metadata."""

    value: Any
    style: CellStyleKind = CellStyleKind.DEFAULT
    hyperlink: Optional[str] = None
    number_format: Optional[str] = None


@dataclass
class ReportSheetSpec:
    """Specification of an individual worksheet in an Excel workbook."""

    name: str
    headers: Sequence[str]
    rows: Sequence[Sequence[ReportCell | Any]]
    total_columns: Sequence[int] = ()
    tab_color: Optional[str] = None


@dataclass(frozen=True)
class ExportOptions:
    """Runtime options controlling workbook persistence and formatting."""

    create_backup: bool = True
    atomic_replace: bool = True
    auto_fit_columns: bool = True
    freeze_panes: bool = True
    max_retries_on_lock: int = 2
    backup_root: Optional[Path] = None
    keep_backups: int = 10


@dataclass(frozen=True)
class ExportResult:
    """Result of exporting an Excel workbook."""

    success: bool
    output_path: Path
    rows_written: int
    backup_path: Optional[Path] = None
    warning: Optional[str] = None


__all__ = [
    "CellStyleKind",
    "ReportCell",
    "ReportSheetSpec",
    "ExportOptions",
    "ExportResult",
]
