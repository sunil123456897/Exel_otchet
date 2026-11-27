"""Экспорт результатов универсальной сверки в Excel (сводный акт).

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from core.infra.excel_backup import backup_existing_excel_output
from core.infra.excel_safety import excel_safe_text
from core.infra.universal_mapping.model import (
    UniversalComparisonResult,
)
from core.infra.utils import atomic_save_workbook


@dataclass(frozen=True)
class _ExporterStyles:
    title: Font
    header: Font
    body: Font
    mono: Font
    bold: Font
    fill_header: PatternFill
    fill_ok: PatternFill
    fill_warn: PatternFill
    fill_err: PatternFill
    border_thin: Border


def _build_exporter_styles() -> _ExporterStyles:
    thin = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )
    return _ExporterStyles(
        title=Font(name="Segoe UI", size=14, bold=True, color="0F172A"),
        header=Font(name="Segoe UI", size=11, bold=True, color="FFFFFF"),
        body=Font(name="Segoe UI", size=10, color="0F172A"),
        mono=Font(name="Consolas", size=10, color="0F172A"),
        bold=Font(name="Segoe UI", size=10, bold=True),
        fill_header=PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid"),
        fill_ok=PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
        fill_warn=PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid"),
        fill_err=PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
        border_thin=thin,
    )


def _write_summary_sheet(
    ws_summary: Worksheet, result: UniversalComparisonResult, st: _ExporterStyles
) -> None:
    ws_summary.title = "📊 Сводка сверки"
    ws_summary["A1"] = "СВОДНЫЙ АКТ УНИВЕРСАЛЬНОЙ СВЕРКИ ТАБЛИЦ"
    ws_summary["A1"].font = st.title
    ws_summary.row_dimensions[1].height = 28

    kpis: List[Tuple[str, Any]] = [
        ("Файл А (Исходный)", excel_safe_text(result.file_a_name)),
        ("Файл Б (Контрольный)", excel_safe_text(result.file_b_name)),
        ("Всего строк в Файле А", result.total_rows_a),
        ("Всего строк в Файле Б", result.total_rows_b),
        ("Общая сумма Файла А", float(result.total_amount_a)),
        ("Общая сумма Файла Б", float(result.total_amount_b)),
        ("Процент сходимости (Match Rate)", f"{result.match_rate_percent}%"),
        ("Полностью сопоставлено (100%)", result.matched_exact_count),
        ("Сопоставлено неточно (Проверить)", result.matched_fuzzy_count),
        ("Расхождения в сумме", result.amount_diff_count),
        ("Строк только в Файле А", result.only_in_a_count),
        ("Строк только в Файле Б", result.only_in_b_count),
    ]

    for row_idx, (k, v) in enumerate(kpis, start=3):
        ws_summary[f"A{row_idx}"] = k
        ws_summary[f"A{row_idx}"].font = st.bold
        ws_summary[f"B{row_idx}"] = excel_safe_text(v)
        ws_summary[f"B{row_idx}"].font = st.mono if isinstance(v, (int, float)) else st.body
        ws_summary[f"A{row_idx}"].border = st.border_thin
        ws_summary[f"B{row_idx}"].border = st.border_thin

    ws_summary.column_dimensions["A"].width = 38
    ws_summary.column_dimensions["B"].width = 30


def _autosize_worksheet(ws: Worksheet) -> None:
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column or 1)
        ws.column_dimensions[col_letter].width = max(12, min(max_len + 4, 45))


_DETAILS_HEADERS = [
    "Статус",
    "Комментарий",
    "А: Идентификатор",
    "А: Наименование",
    "А: Сумма",
    "А: Дата",
    "Б: Идентификатор",
    "Б: Наименование",
    "Б: Сумма",
    "Б: Дата",
    "Расхождение (Дельта)",
]

_DETAILS_STATUS_LABELS = {
    "EXACT": "Сверено",
    "FUZZY_NAME": "Проверить",
    "AMOUNT_DIFF": "Расхождение суммы",
    "ONLY_IN_A": "Только в А",
    "ONLY_IN_B": "Только в Б",
}


def _write_details_row(
    ws_details: Worksheet, row_idx: int, match: Any, st: _ExporterStyles
) -> None:
    status_label = _DETAILS_STATUS_LABELS.get(match.status, match.status)
    fill_color = {"EXACT": st.fill_ok, "FUZZY_NAME": st.fill_warn}.get(match.status, st.fill_err)
    row_vals: list[Any] = [
        excel_safe_text(status_label),
        excel_safe_text(match.comment),
        excel_safe_text(match.row_a.id_val if match.row_a else ""),
        excel_safe_text(match.row_a.name_val if match.row_a else ""),
        float(match.row_a.amount_val) if match.row_a else None,
        excel_safe_text(match.row_a.date_val if match.row_a else ""),
        excel_safe_text(match.row_b.id_val if match.row_b else ""),
        excel_safe_text(match.row_b.name_val if match.row_b else ""),
        float(match.row_b.amount_val) if match.row_b else None,
        excel_safe_text(match.row_b.date_val if match.row_b else ""),
        float(match.delta_amount),
    ]
    for col_idx, val in enumerate(row_vals, start=1):
        cell = ws_details.cell(row=row_idx, column=col_idx, value=val)
        cell.font = st.body
        cell.border = st.border_thin
        if col_idx == 1:
            cell.fill = fill_color
            cell.font = st.bold
            cell.alignment = Alignment(horizontal="center")
        elif col_idx in (5, 9, 11):
            cell.font = st.mono
            cell.alignment = Alignment(horizontal="right")
            if val is not None:
                cell.number_format = "#,##0.00"


def _write_details_sheet(
    ws_details: Worksheet, result: UniversalComparisonResult, st: _ExporterStyles
) -> None:
    for col_idx, h in enumerate(_DETAILS_HEADERS, start=1):
        cell = ws_details.cell(row=1, column=col_idx, value=h)
        cell.font = st.header
        cell.fill = st.fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws_details.row_dimensions[1].height = 24

    for row_idx, match in enumerate(result.matches, start=2):
        _write_details_row(ws_details, row_idx, match, st)

    _autosize_worksheet(ws_details)
    ws_details.auto_filter.ref = ws_details.dimensions


def export_universal_reconciliation_to_excel(
    result: UniversalComparisonResult,
    output_path: Path,
) -> Path:
    """Generate structured, sanitized, atomic Excel workbook of universal reconciliation."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.is_file():
        backup_existing_excel_output(out)

    wb = openpyxl.Workbook()
    try:
        st = _build_exporter_styles()
        ws_summary = wb.active
        assert ws_summary is not None
        _write_summary_sheet(ws_summary, result, st)

        ws_details = wb.create_sheet(title="🔍 Детальная сверка")
        _write_details_sheet(ws_details, result, st)

        atomic_save_workbook(wb, out)
    finally:
        wb.close()

    return out
