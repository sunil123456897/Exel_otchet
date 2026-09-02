"""Excel infrastructure package for deep report writing and persistence.

Encapsulates openpyxl workbook creation, Swiss Financial styling, formula safety,
and atomic file management behind high-level domain specifications.
"""

from __future__ import annotations

from core.infra.excel.report_writer import ExcelReportWriter, FileLockCollisionError
from core.infra.excel.spec import (
    CellStyleKind,
    ExportOptions,
    ExportResult,
    ReportCell,
    ReportSheetSpec,
)

__all__ = [
    "ExcelReportWriter",
    "ReportSheetSpec",
    "ReportCell",
    "CellStyleKind",
    "ExportOptions",
    "ExportResult",
    "FileLockCollisionError",
]
