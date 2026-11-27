"""Tests for Safe Atomic Exporter & Master-Report Workbook Generation (Ticket 07)."""

import pytest
from pathlib import Path
from unittest.mock import patch

import openpyxl

from core.services.pipelines.safe_export_pipeline import (
    SafeExportPipeline,
    ExportRequest,
    ExportResult,
    FileLockCollisionError,
)


def test_safe_export_atomic_write_and_backup(tmp_path: Path) -> None:
    """Verify atomic write to .tmp and creation of timestamped backup in backups/."""
    output_file = tmp_path / "Master_Report.xlsx"

    # 1. Create initial existing file
    wb_initial = openpyxl.Workbook()
    ws_initial = wb_initial.active
    ws_initial.title = "Existing"
    ws_initial.append(["Old Data", 100])
    wb_initial.save(output_file)

    exporter = SafeExportPipeline()

    # 2. Export new workbook
    wb_new = openpyxl.Workbook()
    ws_new = wb_new.active
    ws_new.title = "24.08.2026"
    ws_new.append(["Компания", "Приход", "Расход"])
    ws_new.append(["ООО Ромашка", 150000.50, 0])

    request = ExportRequest(
        workbook=wb_new,
        target_path=output_file,
        backup_root=tmp_path / "backups",
    )

    result: ExportResult = exporter.export_workbook(request)

    assert result.success is True
    assert result.target_path == output_file
    assert result.backup_path is not None
    assert result.backup_path.exists()
    assert output_file.exists()

    # Verify target has new data
    wb_read = openpyxl.load_workbook(output_file)
    assert "24.08.2026" in wb_read.sheetnames
    wb_read.close()


def test_safe_export_file_lock_collision_handling(tmp_path: Path) -> None:
    """Verify PermissionError on locked file raises structured FileLockCollisionError with timestamped alternative."""
    output_file = tmp_path / "Locked_Report.xlsx"
    output_file.write_text("dummy locked file")

    exporter = SafeExportPipeline()
    wb = openpyxl.Workbook()

    request = ExportRequest(
        workbook=wb,
        target_path=output_file,
        backup_root=tmp_path / "backups",
    )

    with patch("os.replace", side_effect=PermissionError("File locked by Excel")):
        with pytest.raises(FileLockCollisionError) as exc_info:
            exporter.export_workbook(request)

        err = exc_info.value
        assert err.target_path == output_file
        assert err.alternative_path is not None
        assert err.alternative_path.name.startswith("Locked_Report_")
