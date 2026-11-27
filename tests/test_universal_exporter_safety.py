"""Security and lifecycle tests for Universal Excel exporter."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest
import python_calamine

from core.infra.universal_mapping.exporter import export_universal_reconciliation_to_excel
from core.infra.universal_mapping.table_io import (
    _inspect_excel_openpyxl,
    _read_excel_raw_rows,
)
from core.infra.universal_mapping.model import (
    ReconciliationMatch,
    UniversalComparisonResult,
    UniversalRow,
)


def _sample_comparison_with_payloads() -> UniversalComparisonResult:
    row_a = UniversalRow(
        raw_index=2,
        id_val="=1+1",
        name_val="+cmd|' /C calc'!A0",
        amount_val=Decimal("-500.00"),
        date_val="01.03.2026",
    )
    row_b = UniversalRow(
        raw_index=3,
        id_val="@SUM(1,2)",
        name_val="-1+2",
        amount_val=Decimal("1250.50"),
        date_val="01.03.2026",
    )
    match = ReconciliationMatch(
        status="AMOUNT_DIFF",
        score=95.0,
        row_a=row_a,
        row_b=row_b,
        delta_amount=Decimal("-1750.50"),
        comment="\t=HYPERLINK(\"http://evil\")",
    )
    return UniversalComparisonResult(
        file_a_name="=EVIL_A.xlsx",
        file_b_name="\r+EVIL_B.xlsx",
        total_rows_a=1,
        total_rows_b=1,
        total_amount_a=Decimal("-500.00"),
        total_amount_b=Decimal("1250.50"),
        amount_diff_count=1,
        matches=[match],
    )


def test_universal_exporter_neutralizes_formula_injection_and_preserves_numbers(
    tmp_path: Path,
) -> None:
    out_path = tmp_path / "universal_safe.xlsx"
    res = _sample_comparison_with_payloads()
    export_universal_reconciliation_to_excel(res, out_path)

    wb = openpyxl.load_workbook(out_path, data_only=False)
    try:
        ws_sum = wb["📊 Сводка сверки"]
        assert ws_sum["B3"].value == "'=EVIL_A.xlsx"
        assert str(ws_sum["B4"].value).startswith("'")
        assert float(ws_sum["B7"].value) == -500.0

        ws_det = wb.worksheets[1]
        row2_vals = [ws_det.cell(2, col).value for col in range(1, ws_det.max_column + 1)]
        row2_strs = [str(v) for v in row2_vals if isinstance(v, str)]
        # Every formula-prefixed string payload from row A/B/ID/comment must be escaped with leading quote.
        escaped = [s for s in row2_strs if s.startswith("'")]
        assert len(escaped) >= 5
        assert any("=1+1" in s for s in escaped)
        assert any("+cmd" in s for s in escaped)
        assert any("@SUM" in s for s in escaped)
        assert any("-1+2" in s for s in escaped)
        assert any("HYPERLINK" in s for s in escaped)
        numeric_floats = [float(v) for v in row2_vals if isinstance(v, (int, float))]
        assert -500.0 in numeric_floats
        assert 1250.5 in numeric_floats
    finally:
        wb.close()

    # Verify workbook handle is completely closed on Windows and target can be unlinked.
    out_path.unlink()
    assert not out_path.exists()


def test_universal_exporter_creates_versioned_backup_on_overwrite(tmp_path: Path) -> None:
    out_path = tmp_path / "report.xlsx"
    res = _sample_comparison_with_payloads()

    export_universal_reconciliation_to_excel(res, out_path)
    backup_dir = tmp_path / "backups" / "excel_outputs" / "report"
    assert not backup_dir.exists()

    # Second write to same existing target must create a backup first.
    export_universal_reconciliation_to_excel(res, out_path)
    backups = list(backup_dir.glob("*_report.xlsx"))
    assert len(backups) == 1
    assert backups[0].stat().st_size > 0


def test_universal_table_io_openpyxl_fallback_handles_banner_and_empty_sheet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    banner_xlsx = tmp_path / "banner.xlsx"
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.append(["Отчет за март 2026"])
        ws.append(["Контрагент", "Сумма", "Дата"])
        ws.append(["ООО Альфа", 1500.0, "01.03.2026"])
        wb.create_sheet("Пустой")
        wb.save(banner_xlsx)
    finally:
        wb.close()

    _, hdrs, sample = _inspect_excel_openpyxl(banner_xlsx, None)
    assert hdrs == ["Контрагент", "Сумма", "Дата"]
    assert len(sample) == 1
    assert sample[0]["Контрагент"] == "ООО Альфа"

    # Force Calamine failure so _read_excel_raw_rows executes openpyxl fallback on both sheets.
    def _boom(_path: str) -> Any:
        raise RuntimeError("calamine unavailable")

    monkeypatch.setattr(python_calamine.CalamineWorkbook, "from_path", _boom)
    rows = _read_excel_raw_rows(banner_xlsx, None, hdrs)
    assert len(rows) == 1
    assert rows[0]["Сумма"] == 1500.0

    empty_rows = _read_excel_raw_rows(banner_xlsx, "Пустой", hdrs)
    assert empty_rows == []
