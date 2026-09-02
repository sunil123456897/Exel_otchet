"""Safe Excel Workbook Writer and Atomic Persistence Infrastructure.

Delegates core atomic persistence, backup, and collision handling to ExcelReportWriter.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import openpyxl

from core.infra.excel import (
    CellStyleKind,
    ExcelReportWriter,
    ExportOptions,
    ExportResult,
    FileLockCollisionError,
    ReportCell,
    ReportSheetSpec,
)

logger = logging.getLogger("ExcelWriter")


def save_workbook_safely(
    workbook: openpyxl.Workbook,
    target_path: Path,
    backup_root: Optional[Path] = None,
    keep_backups: int = 10,
) -> Optional[Path]:
    """Saves workbook atomically with backup creation and lock detection.

    Delegates to ExcelReportWriter while preserving legacy exception semantics.
    Returns the backup path if created, or None.
    """
    writer = ExcelReportWriter()
    res = writer.save_workbook(
        workbook=workbook,
        target_path=target_path,
        options=ExportOptions(
            create_backup=True,
            backup_root=backup_root,
            keep_backups=keep_backups,
            atomic_replace=True,
        ),
        raise_on_lock=True,
    )
    return res.backup_path


__all__ = [
    "CellStyleKind",
    "ExcelReportWriter",
    "ExportOptions",
    "ExportResult",
    "FileLockCollisionError",
    "ReportCell",
    "ReportSheetSpec",
    "save_workbook_safely",
]
