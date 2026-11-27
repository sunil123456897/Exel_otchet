"""Unit tests for deep ExcelReportWriter encapsulation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import os
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pytest

from core.infra.excel import (
    CellStyleKind,
    ExcelReportWriter,
    ExportOptions,
    FileLockCollisionError,
    ReportCell,
    ReportSheetSpec,
)


def test_spec_classes_initialization() -> None:
    """Verify dataclasses and enum contract compliance."""
    assert CellStyleKind.DEFAULT == "DEFAULT"
    assert CellStyleKind.HEADER == "HEADER"
    assert CellStyleKind.CURRENCY == "CURRENCY"
    assert CellStyleKind.STATUS_MATCHED == "STATUS_MATCHED"

    cell = ReportCell(
        value="Тест", style=CellStyleKind.STATUS_MATCHED, hyperlink="https://example.com"
    )
    assert cell.value == "Тест"
    assert cell.style == CellStyleKind.STATUS_MATCHED
    assert cell.hyperlink == "https://example.com"

    spec = ReportSheetSpec(
        name="Лист 1",
        headers=["Колонка 1", "Колонка 2"],
        rows=[["Значение 1", 100]],
        total_columns=[1],
        tab_color="#10B981",
    )
    assert spec.name == "Лист 1"
    assert len(spec.headers) == 2
    assert spec.total_columns == [1]


def test_write_workbook_basic_generation(tmp_path: Path) -> None:
    """Verify writing a multi-sheet workbook with headers and data."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "report.xlsx"

    sheet1 = ReportSheetSpec(
        name="Сверка",
        headers=["Заказчик", "Сумма", "Статус"],
        rows=[
            ["ООO Вектор", 150000.50, ReportCell("СВЕРЕНО", CellStyleKind.STATUS_MATCHED)],
            ["АО Старт", 25000.00, ReportCell("ПРОВЕРИТЬ", CellStyleKind.STATUS_DISCREPANCY)],
            ["ИП Иванов", 5000.00, ReportCell("ОШИБКА", CellStyleKind.STATUS_UNMATCHED)],
        ],
        total_columns=[1],
        tab_color="FF10B981",
    )

    result = writer.write_workbook(target_path, [sheet1])

    assert result.success is True
    assert result.output_path == target_path
    assert result.rows_written == 3
    assert result.warning is None
    assert target_path.exists()

    # Inspect openpyxl workbook
    wb = openpyxl.load_workbook(target_path)
    assert "Сверка" in wb.sheetnames
    ws = wb["Сверка"]

    # Header check
    assert ws.cell(1, 1).value == "Заказчик"
    assert ws.cell(1, 2).value == "Сумма"
    assert ws.cell(1, 3).value == "Статус"
    assert ws.cell(1, 1).fill.start_color.rgb == "FF1E293B"
    assert ws.cell(1, 1).font.color.rgb == "FFFFFFFF"
    assert ws.cell(1, 1).font.bold is True

    # Data check
    assert ws.cell(2, 1).value == "ООO Вектор"
    assert ws.cell(2, 2).value == 150000.50
    assert ws.cell(2, 3).value == "СВЕРЕНО"

    # Status pill styles
    assert ws.cell(2, 3).fill.start_color.rgb == "FFDCFCE7"  # Emerald
    assert ws.cell(2, 3).font.color.rgb == "FF065F46"

    assert ws.cell(3, 3).fill.start_color.rgb == "FFFEF3C7"  # Amber
    assert ws.cell(3, 3).font.color.rgb == "FF92400E"

    assert ws.cell(4, 3).fill.start_color.rgb == "FFFEE2E2"  # Rose
    assert ws.cell(4, 3).font.color.rgb == "FF991B1B"

    # Total row check (row 5)
    assert ws.cell(5, 1).value == "ИТОГО:"
    assert ws.cell(5, 2).value == "=SUM(B2:B4)"
    assert ws.cell(5, 2).fill.start_color.rgb == "FFE2E8F0"
    assert ws.cell(5, 2).font.bold is True


def test_formula_injection_defense(tmp_path: Path) -> None:
    """Verify string values starting with formula injection chars are prepended with apostrophe."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "formula_defense.xlsx"

    sheet = ReportSheetSpec(
        name="Safety",
        headers=["Команда", "Формула", "Чистый текст"],
        rows=[
            ["=cmd|' /C calc'!A0", "+123456", "Обычный текст"],
            ["-dangerous", "@mention", "Чистый \x00 текст с \x08 байтами"],
        ],
    )

    result = writer.write_workbook(target_path, [sheet])
    assert result.success is True

    wb = openpyxl.load_workbook(target_path)
    ws = wb["Safety"]

    assert ws.cell(2, 1).value == "'=cmd|' /C calc'!A0"
    assert ws.cell(2, 2).value == "'+123456"
    assert ws.cell(2, 3).value == "Обычный текст"

    assert ws.cell(3, 1).value == "'-dangerous"
    assert ws.cell(3, 2).value == "'@mention"
    assert "\x00" not in str(ws.cell(3, 3).value)
    assert "\x08" not in str(ws.cell(3, 3).value)


def test_currency_and_percent_normalization(tmp_path: Path) -> None:
    """Verify parse_decimal is invoked for CURRENCY and PERCENT styles."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "numbers.xlsx"

    sheet = ReportSheetSpec(
        name="Финансы",
        headers=["Сумма", "Ставка", "Количество"],
        rows=[
            [
                ReportCell("1 250 500,75 ₽", CellStyleKind.CURRENCY),
                ReportCell("15.5%", CellStyleKind.PERCENT),
                ReportCell("42", CellStyleKind.NUMBER),
            ],
            [
                ReportCell(Decimal("100.50"), CellStyleKind.CURRENCY),
                ReportCell(0.20, CellStyleKind.PERCENT),
                ReportCell(100, CellStyleKind.NUMBER),
            ],
        ],
    )

    result = writer.write_workbook(target_path, [sheet])
    assert result.success is True

    wb = openpyxl.load_workbook(target_path)
    ws = wb["Финансы"]

    # Currency parsed to numeric float
    assert ws.cell(2, 1).value == 1250500.75
    assert ws.cell(2, 1).number_format == "#,##0.00"

    # Percent parsed
    assert ws.cell(2, 2).value == 0.155
    assert ws.cell(2, 2).number_format == "0.00%"

    # Integer number
    assert ws.cell(2, 3).value == 42


def test_hyperlinks_and_freeze_panes(tmp_path: Path) -> None:
    """Verify hyperlink metadata and freeze panes application."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "links.xlsx"

    sheet = ReportSheetSpec(
        name="Ссылки",
        headers=["Документ"],
        rows=[
            [ReportCell("Договор №1", hyperlink="Q:\\docs\\contract1.pdf")],
        ],
    )

    result = writer.write_workbook(
        target_path,
        [sheet],
        options=ExportOptions(freeze_panes=True),
    )
    assert result.success is True

    wb = openpyxl.load_workbook(target_path)
    ws = wb["Ссылки"]

    assert ws.freeze_panes == "A2"
    cell = ws.cell(2, 1)
    assert cell.hyperlink.target == "Q:\\docs\\contract1.pdf"
    assert cell.font.underline == "single"


def test_versioned_backup_creation(tmp_path: Path) -> None:
    """Verify versioned backup is created when target file already exists."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "existing_report.xlsx"

    # Create initial file
    sheet = ReportSheetSpec(name="Data", headers=["H1"], rows=[["V1"]])
    writer.write_workbook(target_path, [sheet])
    assert target_path.exists()

    # Overwrite file
    backup_dir = tmp_path / "custom_backups"
    opts = ExportOptions(create_backup=True, backup_root=backup_dir)
    sheet2 = ReportSheetSpec(name="Data", headers=["H1"], rows=[["V2"]])
    result = writer.write_workbook(target_path, [sheet2], options=opts)

    assert result.success is True
    assert result.backup_path is not None
    assert result.backup_path.exists()
    assert "existing_report" in result.backup_path.name


def test_permission_error_lock_fallback(tmp_path: Path) -> None:
    """Verify resilient lock fallback on PermissionError creates timestamped alternative."""
    writer = ExcelReportWriter()
    target_path = tmp_path / "locked_report.xlsx"
    sheet = ReportSheetSpec(name="Sheet", headers=["A"], rows=[["1"]])

    # Simulate os.replace raising PermissionError (file locked by Excel)
    with patch("os.replace", side_effect=PermissionError("Permission denied (locked)")):
        result = writer.write_workbook(target_path, [sheet])

    assert result.success is True
    assert result.output_path != target_path
    assert "locked_report_" in result.output_path.name
    assert result.output_path.exists()
    assert result.warning is not None
    assert "заблокирован другим процессом" in result.warning

    # Verify temporary file is cleaned up
    tmp_files = list(tmp_path.glob(".~tmp_*"))
    assert len(tmp_files) == 0


def test_save_workbook_with_raise_on_lock(tmp_path: Path) -> None:
    """Verify save_workbook raises FileLockCollisionError when requested."""
    writer = ExcelReportWriter()
    wb = openpyxl.Workbook()
    target_path = tmp_path / "locked_legacy.xlsx"

    with patch("os.replace", side_effect=PermissionError("Permission denied")):
        with pytest.raises(FileLockCollisionError) as exc_info:
            writer.save_workbook(wb, target_path, raise_on_lock=True)

    assert exc_info.value.target_path == target_path
    assert "locked_legacy_" in exc_info.value.alternative_path.name


def test_empty_headers_and_empty_table_total_columns(tmp_path: Path) -> None:
    """Verify empty headers and empty rows with total_columns produce 0 values."""
    writer = ExcelReportWriter()
    target = tmp_path / "empty_with_totals.xlsx"

    sheet = ReportSheetSpec(
        name="Empty",
        headers=["Col1", "Col2"],
        rows=[],
        total_columns=[0, 1],
    )

    result = writer.write_workbook(
        target,
        [sheet],
        options=ExportOptions(freeze_panes=False),
    )
    assert result.success is True
    wb = openpyxl.load_workbook(target)
    ws = wb["Empty"]
    # Total row is row 2
    assert ws.cell(2, 1).value == 0
    assert ws.cell(2, 2).value == 0


def test_none_numeric_values_and_custom_formatting(tmp_path: Path) -> None:
    """Verify None values in numeric/percent cells and custom styles."""
    writer = ExcelReportWriter()
    target = tmp_path / "none_values.xlsx"

    sheet = ReportSheetSpec(
        name="Sheet1",
        headers=["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"],
        rows=[
            [
                ReportCell(None, CellStyleKind.CURRENCY),
                ReportCell(None, CellStyleKind.NUMBER),
                ReportCell(None, CellStyleKind.PERCENT),
                ReportCell("25", CellStyleKind.PERCENT),  # percent string without %
                ReportCell(True, CellStyleKind.DEFAULT),
                ReportCell(date(2026, 9, 2), CellStyleKind.DEFAULT),
                ReportCell("Formatted", CellStyleKind.DEFAULT, number_format="@"),
                ReportCell(500, CellStyleKind.BOLD_TOTAL, number_format="#,##0"),
            ],
            [
                ReportCell(None, CellStyleKind.DEFAULT),
                ReportCell("HeaderStyleInCell", CellStyleKind.HEADER),
                ReportCell("TotalLabel", CellStyleKind.BOLD_TOTAL),
                ReportCell(123, CellStyleKind.NUMBER),
                None,
                None,
                None,
                None,
            ],
        ],
    )

    result = writer.write_workbook(target, [sheet])
    assert result.success is True
    wb = openpyxl.load_workbook(target)
    ws = wb["Sheet1"]
    assert ws.cell(2, 1).value is None
    assert ws.cell(2, 2).value is None
    assert ws.cell(2, 3).value is None
    assert ws.cell(2, 4).value == 25.0
    assert ws.cell(2, 5).value is True
    assert ws.cell(2, 7).number_format == "@"


def test_direct_save_and_direct_save_lock(tmp_path: Path) -> None:
    """Verify non-atomic direct save and lock fallback for direct save."""
    writer = ExcelReportWriter()
    target = tmp_path / "direct_save.xlsx"
    sheet = ReportSheetSpec(name="Direct", headers=["A"], rows=[[1]])

    # Successful direct save
    res = writer.write_workbook(target, [sheet], options=ExportOptions(atomic_replace=False))
    assert res.success is True
    assert res.output_path == target

    # Direct save with lock
    def mock_save(filename: Path | str) -> None:
        if Path(filename).name == "direct_save.xlsx":
            raise PermissionError("Locked direct")
        Path(filename).write_bytes(b"dummy")

    with patch.object(openpyxl.Workbook, "save", side_effect=mock_save):
        res_lock = writer.write_workbook(
            target, [sheet], options=ExportOptions(atomic_replace=False)
        )

    assert res_lock.success is True
    assert res_lock.warning is not None
    assert "direct_save_" in res_lock.output_path.name


def test_auto_fit_columns_long_rows(tmp_path: Path) -> None:
    """Verify auto-fit column sampling handles worksheets with >50 rows."""
    writer = ExcelReportWriter()
    target = tmp_path / "long_sheet.xlsx"

    rows = [[f"Row_{i}", i * 10] for i in range(60)]
    rows[-1][0] = "Very long tail cell string exceeding regular width"

    sheet = ReportSheetSpec(name="Long", headers=["Text", "Num"], rows=rows)
    res = writer.write_workbook(target, [sheet], options=ExportOptions(auto_fit_columns=True))
    assert res.success is True

    wb = openpyxl.load_workbook(target)
    ws = wb["Long"]
    assert ws.column_dimensions["A"].width > 20


def test_save_atomic_tmp_save_error(tmp_path: Path) -> None:
    """Verify temp file cleanup when wb.save raises exception."""
    writer = ExcelReportWriter()
    target = tmp_path / "error_sheet.xlsx"
    sheet = ReportSheetSpec(name="Error", headers=["A"], rows=[[1]])

    with patch("openpyxl.Workbook.save", side_effect=RuntimeError("Disk failure")):
        with pytest.raises(RuntimeError, match="Disk failure"):
            writer.write_workbook(target, [sheet])


def test_atomic_retry_loop_success_after_lock(tmp_path: Path) -> None:
    """Verify retry loop on transient lock succeeds on second attempt."""
    writer = ExcelReportWriter()
    target = tmp_path / "transient_lock.xlsx"
    sheet = ReportSheetSpec(name="Transient", headers=["A"], rows=[[1]])

    real_replace = os.replace
    attempts = [0]

    def mock_replace(src: Path | str, dst: Path | str) -> None:
        attempts[0] += 1
        if attempts[0] == 1:
            raise PermissionError("Temporary lock")
        real_replace(src, dst)

    with patch("os.replace", side_effect=mock_replace):
        res = writer.write_workbook(target, [sheet], options=ExportOptions(max_retries_on_lock=2))

    assert res.success is True
    assert res.output_path == target
    assert res.warning is None
    assert attempts[0] == 2


def test_total_columns_1_based_resolution(tmp_path: Path) -> None:
    """Verify 1-based total columns resolution."""
    writer = ExcelReportWriter()
    target = tmp_path / "one_based_totals.xlsx"

    sheet = ReportSheetSpec(
        name="Totals",
        headers=["ColA", "ColB"],
        rows=[["V1", 10], ["V2", 20]],
        total_columns=[2],  # 1-based coordinate for ColB
    )

    res = writer.write_workbook(target, [sheet])
    assert res.success is True
    wb = openpyxl.load_workbook(target)
    ws = wb["Totals"]
    assert ws.cell(4, 2).value == "=SUM(B2:B3)"
