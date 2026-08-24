"""Safe Excel Workbook Writer and Atomic Persistence Infrastructure."""

from __future__ import annotations

import datetime
import logging
import os
from pathlib import Path
from typing import Optional

import openpyxl

from core.infra.excel_backup import backup_existing_excel_output

logger = logging.getLogger("ExcelWriter")


class FileLockCollisionError(Exception):
    """Raised when target Excel file is locked or open in Excel."""

    def __init__(self, target_path: Path, alternative_path: Path) -> None:
        self.target_path = target_path
        self.alternative_path = alternative_path
        super().__init__(
            f"Файл '{target_path.name}' заблокирован другим процессом. "
            f"Закройте файл или сохраните под именем '{alternative_path.name}'."
        )


def save_workbook_safely(
    workbook: openpyxl.Workbook,
    target_path: Path,
    backup_root: Optional[Path] = None,
    keep_backups: int = 10,
) -> Optional[Path]:
    """Saves workbook atomically with backup creation and lock detection.

    Returns the backup path if created, or None.
    """
    target = Path(target_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    # 1. Versioned backup
    backup_path: Optional[Path] = None
    if target.exists() and target.is_file():
        backup_path = backup_existing_excel_output(
            output_path=target,
            backup_root=backup_root,
            keep=keep_backups,
        )

    # 2. Write to temporary file
    temp_file = target.with_name(f".~tmp_{target.name}_{os.getpid()}")
    try:
        workbook.save(temp_file)
    except Exception as e:
        if temp_file.exists():
            temp_file.unlink(missing_ok=True)
        logger.error("Failed to save temporary workbook: %s", e, exc_info=True)
        raise

    # 3. Atomic replace
    try:
        os.replace(temp_file, target)
    except (PermissionError, OSError) as pe:
        logger.warning("Target file is locked (%s): %s", target, pe)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        alternative_path = target.with_name(f"{target.stem}_{stamp}{target.suffix}")
        temp_file.unlink(missing_ok=True)
        raise FileLockCollisionError(target, alternative_path) from pe

    return backup_path
