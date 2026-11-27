"""Regression tests for 0-based total_columns alignment and chronological sheet sorting."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import openpyxl

from core.domain.matching import (
    CascadeMatchSummary,
    MatchCandidate,
    MatchResultItem,
)
from core.infra.excel import ExcelReportWriter, ExportOptions
from core.infra.export_helpers import reorder_workbook_sheets, sheet_sort_key
from core.services.consolidation_engine import ConsolidationEngine
from core.services.reconciliation_formatter import build_reconciliation_sheet_spec
from core.services.rsch_engine import RschEngine


def _sum_columns_in_total_row(xlsx_path: Path, sheet_name: str) -> list[int]:
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    try:
        ws = wb[sheet_name]
        last_row = ws.max_row
        return [
            col_idx
            for col_idx in range(1, ws.max_column + 1)
            if isinstance(ws.cell(last_row, col_idx).value, str)
            and str(ws.cell(last_row, col_idx).value).startswith("=SUM(")
        ]
    finally:
        wb.close()


def test_consolidation_build_sheets_zero_based_totals_and_date_order(tmp_path: Path) -> None:
    rows = [
        {
            "Дата": "10.03.2026",
            "Источник": "S1",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "ООО Альфа",
            "ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)": "ИП Тест",
            "сумма платежа ПРИХОД": "1000.00",
            "сумма платежа РАСХОД": "0",
            "комиссия": "10",
            "ИТОГ": "990.00",
            "% посредника": "1",
            "посредник 1(кэш)": "50.00",
            "посредник 2": "25.00",
            "фильтры": "",
        },
        {
            "Дата": "09.03.2026",
            "Источник": "S2",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "ООО Бета",
            "ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)": "ИП Тест",
            "сумма платежа ПРИХОД": "2000.00",
            "сумма платежа РАСХОД": "100.00",
            "комиссия": "0",
            "ИТОГ": "1900.00",
            "% посредника": "0",
            "посредник 1(кэш)": "0",
            "посредник 2": "0",
            "фильтры": "",
        },
        {
            "Дата": "29.12.2025",
            "Источник": "S0",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "ООО Гамма",
            "ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)": "ИП Тест",
            "сумма платежа ПРИХОД": "500.00",
            "сумма платежа РАСХОД": "0",
            "комиссия": "0",
            "ИТОГ": "500.00",
            "% посредника": "0",
            "посредник 1(кэш)": "0",
            "посредник 2": "0",
            "фильтры": "",
        },
    ]

    engine = ConsolidationEngine()
    specs = engine._build_sheets(rows, target_date="all", curator=None)
    sheet_names = [s.name for s in specs]
    date_tabs = [name for name in sheet_names if "." in name]
    assert date_tabs == ["29.12.2025", "09.03.2026", "10.03.2026"]
    assert specs[0].total_columns == [3, 4, 6, 8, 9]

    out_path = tmp_path / "consolidation_totals.xlsx"
    res = ExcelReportWriter().write_workbook(
        target_path=out_path,
        sheets=specs,
        options=ExportOptions(create_backup=False, atomic_replace=True),
    )
    assert res.success is True
    # 0-based [3, 4, 6, 8, 9] -> 1-based Excel cols [4, 5, 7, 9, 10]
    assert _sum_columns_in_total_row(out_path, date_tabs[0]) == [4, 5, 7, 9, 10]


def test_rsch_build_sheets_zero_based_totals_and_sorting(tmp_path: Path) -> None:
    rows = [
        {
            "date": "01.04.2026",
            "executor": "Исп1",
            "customer": "Заказчик А",
            "contractor": "КА1",
            "comment": "c1",
            "income": 150.0,
            "expense": 0.0,
            "account": "40702",
            "source": "src.xlsx",
        },
        {
            "date": "10.03.2026",
            "executor": "Исп2",
            "customer": "Заказчик Б",
            "contractor": "КА2",
            "comment": "c2",
            "income": 200.0,
            "expense": 50.0,
            "account": "40702",
            "source": "src.xlsx",
        },
        {
            "date": "09.03.2026",
            "executor": "Исп3",
            "customer": "Заказчик В",
            "contractor": "КА3",
            "comment": "c3",
            "income": 300.0,
            "expense": 0.0,
            "account": "40702",
            "source": "src.xlsx",
        },
    ]

    engine = RschEngine()
    all_specs = engine._build_sheets_spec(rows, "all", "01.03.2026")
    assert [s.name for s in all_specs] == ["СВОД"]
    assert all_specs[0].total_columns == [5, 6]

    period_specs = engine._build_sheets_spec(rows, "period", "01.03.2026")
    assert [s.name for s in period_specs] == ["09.03.2026", "10.03.2026", "01.04.2026"]
    assert all(s.total_columns == [4, 5] for s in period_specs)

    out_all = tmp_path / "rsch_all.xlsx"
    out_period = tmp_path / "rsch_period.xlsx"
    writer = ExcelReportWriter()
    assert writer.write_workbook(out_all, all_specs, ExportOptions(create_backup=False)).success
    assert writer.write_workbook(out_period, period_specs, ExportOptions(create_backup=False)).success

    # "СВОД" 0-based [5, 6] -> 1-based [6, 7]; daily sheets [4, 5] -> 1-based [5, 6]
    assert _sum_columns_in_total_row(out_all, "СВОД") == [6, 7]
    assert _sum_columns_in_total_row(out_period, "09.03.2026") == [5, 6]


def test_reconciliation_sheet_spec_zero_based_totals(tmp_path: Path) -> None:
    prim = MatchCandidate(
        id="m1",
        identifier="ООО Альфа",
        amount=Decimal("1000.00"),
        extra_info={"customer": "ООО Альфа", "executor": "Исп1"},
    )
    sec = MatchCandidate(
        id="r1",
        identifier="ООО Альфа",
        amount=Decimal("990.00"),
        extra_info={"customer": "ООО Альфа", "contractor": "Банк", "account": "40702"},
    )
    summary = CascadeMatchSummary(
        total_primary=1,
        matched_exact=0,
        matched_alias=0,
        matched_fuzzy=1,
        unmapped=0,
        match_rate=1.0,
        matches=[
            MatchResultItem(
                status="fuzzy",
                primary=prim,
                matched=sec,
                score=0.95,
                discrepancy=Decimal("10.00"),
                reason="tolerance_review",
            )
        ],
    )

    spec, matched_c, disc_c, unmapped_c = build_reconciliation_sheet_spec(
        "Борис", summary, Decimal("0.00")
    )
    assert (matched_c, disc_c, unmapped_c) == (1, 1, 0)
    assert list(spec.total_columns) == [4, 7, 8]

    out_path = tmp_path / "recon_totals.xlsx"
    res = ExcelReportWriter().write_workbook(
        out_path, [spec], ExportOptions(create_backup=False)
    )
    assert res.success is True
    # 0-based [4, 7, 8] -> 1-based Excel cols [5, 8, 9]
    assert _sum_columns_in_total_row(out_path, "Борис") == [5, 8, 9]


def test_reorder_workbook_sheets_cross_year_chronology() -> None:
    wb = openpyxl.Workbook()
    try:
        wb.active.title = "СВОД"
        for tab in ["01.02.2026", "10.01.2026", "29.12.2025", "ВСЕ ОПЕРАЦИИ", "02.01.2026"]:
            wb.create_sheet(tab)
        reorder_workbook_sheets(wb)
        assert wb.sheetnames == [
            "29.12.2025",
            "02.01.2026",
            "10.01.2026",
            "01.02.2026",
            "ВСЕ ОПЕРАЦИИ",
            "СВОД",
        ]
        assert sheet_sort_key("29.12.2025") < sheet_sort_key("02.01.2026") < sheet_sort_key("01.02.2026")
    finally:
        wb.close()
