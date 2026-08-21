"""Экспорт результатов универсальной сверки в Excel (сводный акт).

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.infra.universal_mapping.model import (
    UniversalComparisonResult,
)

def export_universal_reconciliation_to_excel(
    result: UniversalComparisonResult,
    output_path: Path,
) -> Path:
    """Generate structured, colored Excel workbook of universal reconciliation."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    try:
        # Sheet 1: Summary KPI
        ws_summary = wb.active
        assert ws_summary is not None
        ws_summary.title = "📊 Сводка сверки"

        # Sheet 2: Detailed Reconciliation Table
        ws_details = wb.create_sheet(title="🔍 Детальная сверка")

        # Styling Tokens
        f_title = Font(name="Segoe UI", size=14, bold=True, color="0F172A")
        f_header = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        f_body = Font(name="Segoe UI", size=10, color="0F172A")
        f_mono = Font(name="Consolas", size=10, color="0F172A")

        fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        fill_ok = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
        fill_warn = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid")
        fill_err = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

        thin_border = Border(
            left=Side(style="thin", color="E2E8F0"),
            right=Side(style="thin", color="E2E8F0"),
            top=Side(style="thin", color="E2E8F0"),
            bottom=Side(style="thin", color="E2E8F0"),
        )

        # 1. Populate Summary Sheet
        ws_summary["A1"] = "СВОДНЫЙ АКТ УНИВЕРСАЛЬНОЙ СВЕРКИ ТАБЛИЦ"
        ws_summary["A1"].font = f_title
        ws_summary.row_dimensions[1].height = 28

        kpis: List[Tuple[str, Any]] = [
            ("Файл А (Исходный)", result.file_a_name),
            ("Файл Б (Контрольный)", result.file_b_name),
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
            ws_summary[f"A{row_idx}"].font = Font(name="Segoe UI", size=10, bold=True)
            ws_summary[f"B{row_idx}"] = v
            ws_summary[f"B{row_idx}"].font = f_mono if isinstance(v, (int, float)) else f_body
            ws_summary[f"A{row_idx}"].border = thin_border
            ws_summary[f"B{row_idx}"].border = thin_border

        ws_summary.column_dimensions["A"].width = 38
        ws_summary.column_dimensions["B"].width = 30

        # 2. Populate Detailed Sheet
        headers_details = [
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

        for col_idx, h in enumerate(headers_details, start=1):
            cell = ws_details.cell(row=1, column=col_idx, value=h)
            cell.font = f_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws_details.row_dimensions[1].height = 24

        for row_idx, m in enumerate(result.matches, start=2):
            status_label = {
                "EXACT": "Сверено",
                "FUZZY_NAME": "Проверить",
                "AMOUNT_DIFF": "Расхождение суммы",
                "ONLY_IN_A": "Только в А",
                "ONLY_IN_B": "Только в Б",
            }.get(m.status, m.status)

            fill_color = (
                fill_ok
                if m.status == "EXACT"
                else (fill_warn if m.status == "FUZZY_NAME" else fill_err)
            )

            id_a = m.row_a.id_val if m.row_a else ""
            name_a = m.row_a.name_val if m.row_a else ""
            amt_a = float(m.row_a.amount_val) if m.row_a else None
            date_a = m.row_a.date_val if m.row_a else ""

            id_b = m.row_b.id_val if m.row_b else ""
            name_b = m.row_b.name_val if m.row_b else ""
            amt_b = float(m.row_b.amount_val) if m.row_b else None
            date_b = m.row_b.date_val if m.row_b else ""

            delta_val = float(m.delta_amount)

            row_vals = [
                status_label,
                m.comment,
                id_a,
                name_a,
                amt_a,
                date_a,
                id_b,
                name_b,
                amt_b,
                date_b,
                delta_val,
            ]

            for col_idx, val in enumerate(row_vals, start=1):
                cell = ws_details.cell(row=row_idx, column=col_idx, value=val)
                cell.font = f_body
                cell.border = thin_border
                if col_idx == 1:
                    cell.fill = fill_color
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                    cell.alignment = Alignment(horizontal="center")
                elif col_idx in (5, 9, 11):
                    cell.font = f_mono
                    cell.alignment = Alignment(horizontal="right")
                    if val is not None:
                        cell.number_format = "#,##0.00"

        # Auto-fit column widths
        for col in ws_details.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_details.column_dimensions[col_letter].width = max(12, min(max_len + 4, 45))

        ws_details.auto_filter.ref = ws_details.dimensions

        wb.save(out)
    finally:
        wb.close()

    return out
