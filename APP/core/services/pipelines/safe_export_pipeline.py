"""Safe Atomic Exporter Pipeline (Ticket 07 & 09 Clean Architecture)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from core.infra.excel_writer import (
    FileLockCollisionError,
    save_workbook_safely,
)

logger = logging.getLogger("SafeExportPipeline")

__all__ = [
    "ExportRequest",
    "ExportResult",
    "FileLockCollisionError",
    "SafeExportPipeline",
]


@dataclass
class ExportRequest:
    workbook: Any
    target_path: Path
    backup_root: Optional[Path] = None
    keep_backups: int = 10


@dataclass
class ExportResult:
    success: bool
    target_path: Path
    backup_path: Optional[Path] = None
    written_sheets: int = 0
    elapsed_seconds: float = 0.0


class SafeExportPipeline:
    """Orchestrates workbook export delegating physical I/O to infra writer."""

    def export_workbook(self, request: ExportRequest) -> ExportResult:
        backup_path = save_workbook_safely(
            workbook=request.workbook,
            target_path=request.target_path,
            backup_root=request.backup_root,
            keep_backups=request.keep_backups,
        )

        sheet_count = len(getattr(request.workbook, "sheetnames", []))

        return ExportResult(
            success=True,
            target_path=request.target_path,
            backup_path=backup_path,
            written_sheets=sheet_count,
        )
