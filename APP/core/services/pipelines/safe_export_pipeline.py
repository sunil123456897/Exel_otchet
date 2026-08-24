"""Safe Atomic Exporter Pipeline (Ticket 07)."""

from __future__ import annotations

import datetime
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import openpyxl

from core.infra.excel_backup import backup_existing_excel_output

logger = logging.getLogger("SafeExportPipeline")


class FileLockCollisionError(Exception):
    """Raised when target Excel file is actively open/locked in another process."""

    def __init__(self, target_path: Path, alternative_path: Path) -> None:
        self.target_path = target_path
        self.alternative_path = alternative_path
        msg = (
            f"Файл '{target_path.name}' заблокирован другим процессом (например, открыт в Excel). "
            f"Закройте файл и повторите попытку, либо сохраните под именем '{alternative_path.name}'."
        )
        super().__init__(msg)


@dataclass
class ExportRequest:
    workbook: openpyxl.Workbook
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
    """Guarantees zero file corruption via atomic writes, backups, and file lock collision detection."""

    def export_workbook(self, request: ExportRequest) -> ExportResult:
        target = Path(request.target_path).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)

        # 1. Automatic versioned backup if existing file is present
        backup_path: Optional[Path] = None
        if target.exists() and target.is_file():
            backup_path = backup_existing_excel_output(
                output_path=target,
                backup_root=request.backup_root,
                keep=request.keep_backups,
            )

        # 2. Write to atomic temporary file in the same directory
        temp_file = target.with_name(f".~tmp_{target.name}_{os.getpid()}")

        try:
            request.workbook.save(temp_file)
        except Exception as e:
            if temp_file.exists():
                temp_file.unlink(missing_ok=True)
            logger.error("Failed to save temporary workbook: %s", e, exc_info=True)
            raise

        # 3. Atomic replacement
        try:
            os.replace(temp_file, target)
        except (PermissionError, OSError) as pe:
            logger.warning("Target file is locked (%s): %s", target, pe)
            # Create timestamped alternative
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            alternative_path = target.with_name(f"{target.stem}_{stamp}{target.suffix}")

            # Keep temp file cleaned up if we can't replace
            temp_file.unlink(missing_ok=True)
            raise FileLockCollisionError(target, alternative_path) from pe

        return ExportResult(
            success=True,
            target_path=target,
            backup_path=backup_path,
            written_sheets=len(request.workbook.sheetnames),
        )
