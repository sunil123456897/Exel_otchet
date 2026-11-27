"""Unit tests for legacy core.infra.excel_writer compatibility and delegation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import openpyxl
import pytest

from core.infra.excel_writer import (
    CellStyleKind,
    ExcelReportWriter,
    ExportOptions,
    ExportResult,
    FileLockCollisionError,
    ReportCell,
    ReportSheetSpec,
    save_workbook_safely,
)


def test_excel_writer_reexports() -> None:
    """Verify core.infra.excel_writer re-exports all domain contracts."""
    assert CellStyleKind is not None
    assert ExcelReportWriter is not None
    assert ExportOptions is not None
    assert ExportResult is not None
    assert FileLockCollisionError is not None
    assert ReportCell is not None
    assert ReportSheetSpec is not None


def test_save_workbook_safely_basic(tmp_path: Path) -> None:
    """Verify save_workbook_safely persists openpyxl workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "TestSheet"
    ws.cell(1, 1, "Hello World")

    target = tmp_path / "saved_safe.xlsx"
    backup = save_workbook_safely(wb, target)

    assert target.exists()
    assert backup is None  # No prior file to backup

    loaded = openpyxl.load_workbook(target)
    assert loaded["TestSheet"].cell(1, 1).value == "Hello World"


def test_save_workbook_safely_creates_backup(tmp_path: Path) -> None:
    """Verify save_workbook_safely triggers versioned backup when target exists."""
    target = tmp_path / "target_with_backup.xlsx"

    wb1 = openpyxl.Workbook()
    wb1.active.cell(1, 1, "V1")
    save_workbook_safely(wb1, target)

    wb2 = openpyxl.Workbook()
    wb2.active.cell(1, 1, "V2")
    backup = save_workbook_safely(wb2, target)

    assert backup is not None
    assert backup.exists()
    assert "target_with_backup" in backup.name


def test_save_workbook_safely_raises_lock_collision(tmp_path: Path) -> None:
    """Verify save_workbook_safely raises FileLockCollisionError on locked target."""
    wb = openpyxl.Workbook()
    target = tmp_path / "locked_safe.xlsx"

    with patch("os.replace", side_effect=PermissionError("Locked file")):
        with pytest.raises(FileLockCollisionError) as exc_info:
            save_workbook_safely(wb, target)

    assert exc_info.value.target_path == target.resolve()
    assert "locked_safe_" in exc_info.value.alternative_path.name
