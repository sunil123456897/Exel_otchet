from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import openpyxl
from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from core.infra.excel_hyperlinks import apply_cell_hyperlink
from core.infra.excel_backup import backup_existing_excel_output
from core.infra.utils import atomic_save_workbook, is_file_writable, path_exists_with_timeout

from ._format import (
    RSCH_HEADERS,
    RSCH_TABLE_HEADERS,
    DEFAULT_RSCH_TEMPLATE_PATH,
    _excel_safe_text,
    _is_problem_row,
    _snapshot_style,
    _apply_style_snapshot,
    _ensure_header_style,
    _ensure_total_row_style,
    _normalize_legacy_data_row,
    _update_column_widths,
    _apply_column_widths,
    _apply_amount_highlighting,
    _apply_warning_row_highlighting,
    _DATE_ALIGNMENT,
    _StyleSnapshot,
)
from ._collect import _collect_rows_from_workbook, _copy_style, _normalize_source_paths
from ._template import (
    _create_builtin_template_workbook,
    _find_total_row,
    _resolve_template_style_layout,
)

logger = logging.getLogger(__name__)


def _copy_rsch_header_and_view(
    wb_ws: Worksheet,
    template_ws: Worksheet,
    headers: List[str],
    style_layout: Dict[str, Any],
    column_widths: dict[int, int],
    is_table: bool,
) -> None:
    wb_ws.append(headers)
    _update_column_widths(column_widths, headers)
    for col_idx, _ in enumerate(headers, start=1):
        header_source = template_ws.cell(1, style_layout["header_cols"][col_idx])
        _copy_style(header_source, wb_ws.cell(1, col_idx))
        col = get_column_letter(col_idx)
        width_source_col = get_column_letter(style_layout["width_cols"][col_idx])
        src_dim = template_ws.column_dimensions.get(width_source_col)
        if src_dim and src_dim.width:
            wb_ws.column_dimensions[col].width = src_dim.width

    wb_ws.freeze_panes = template_ws.freeze_panes
    wb_ws.sheet_view.zoomScale = template_ws.sheet_view.zoomScale
    wb_ws.sheet_view.showGridLines = template_ws.sheet_view.showGridLines
    wb_ws.sheet_format.defaultRowHeight = template_ws.sheet_format.defaultRowHeight
    header_height = template_ws.row_dimensions[1].height
    if header_height:
        wb_ws.row_dimensions[1].height = header_height
    _ensure_header_style(wb_ws, style_layout["legacy_template"], is_table)


def _rsch_row_values(row: Dict[str, Any], is_table: bool) -> List[Any]:
    base = [
        _excel_safe_text(row["executor"]),
        _excel_safe_text(row["customer"]),
        _excel_safe_text(row["contractor"]),
        _excel_safe_text(row["comment"]),
        row["income"],
        row["expense"],
        _excel_safe_text(row["account"]),
        _excel_safe_text(row["source"]),
    ]
    return [row["date"], *base] if is_table else base


def _write_rsch_total_row(
    ws_out: Worksheet,
    template_ws: Worksheet,
    headers: List[str],
    style_layout: Dict[str, Any],
    is_table: bool,
) -> None:
    income_col = 6 if is_table else 5
    expense_col = 7 if is_table else 6
    total_row_idx = ws_out.max_row + 1
    ws_out.cell(total_row_idx, 1, "ИТОГО:")
    income_letter = get_column_letter(income_col)
    expense_letter = get_column_letter(expense_col)

    if total_row_idx > 2:
        ws_out.cell(total_row_idx, income_col, f"=SUM({income_letter}2:{income_letter}{total_row_idx - 1})")
        ws_out.cell(total_row_idx, expense_col, f"=SUM({expense_letter}2:{expense_letter}{total_row_idx - 1})")
    else:
        ws_out.cell(total_row_idx, income_col, Decimal("0"))
        ws_out.cell(total_row_idx, expense_col, Decimal("0"))

    template_total_row_idx = _find_total_row(template_ws)
    if template_total_row_idx:
        for col_idx in range(1, len(headers) + 1):
            _copy_style(
                template_ws.cell(template_total_row_idx, style_layout["total_cols"][col_idx]),
                ws_out.cell(total_row_idx, col_idx),
            )
    _ensure_total_row_style(
        ws_out,
        total_row_idx,
        style_layout["total_amount_formats"],
        force_normalize=style_layout["legacy_template"],
        is_table=is_table,
    )
    ws_out.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, total_row_idx - 1)}"


def _write_rsch_sheet(
    wb_out: Workbook,
    template_ws: Worksheet,
    sheet_name: str,
    rows: List[Dict[str, Any]],
    *,
    first_sheet: bool,
    is_table: bool = False,
) -> None:
    ws_out = wb_out.active if first_sheet else wb_out.create_sheet()
    assert ws_out is not None
    ws_out.title = sheet_name

    style_layout = _resolve_template_style_layout(template_ws, is_table)
    headers = RSCH_TABLE_HEADERS if is_table else RSCH_HEADERS
    column_widths: dict[int, int] = {}
    _copy_rsch_header_and_view(ws_out, template_ws, headers, style_layout, column_widths, is_table)

    template_data_row_idx = 2 if template_ws.max_row >= 2 else 1
    data_style_snapshots: Dict[int, _StyleSnapshot] = {
        col_idx: _snapshot_style(
            template_ws.cell(template_data_row_idx, style_layout["data_cols"][col_idx])
        )
        for col_idx in range(1, len(headers) + 1)
    }

    hyperlink_source_col = 9 if is_table else 8
    from copy import copy

    for row in rows:
        values = _rsch_row_values(row, is_table)
        _update_column_widths(column_widths, values)
        ws_out.append(values)
        curr_idx = ws_out.max_row
        for col_idx in range(1, len(headers) + 1):
            _apply_style_snapshot(ws_out.cell(curr_idx, col_idx), data_style_snapshots[col_idx])
        if is_table:
            ws_out.cell(curr_idx, 1).number_format = "dd.mm.yyyy"
            ws_out.cell(curr_idx, 1).alignment = copy(_DATE_ALIGNMENT)
        if style_layout["legacy_template"]:
            _normalize_legacy_data_row(ws_out, curr_idx, style_layout["detail_amount_formats"], is_table)
        if _is_problem_row(row):
            _apply_warning_row_highlighting(ws_out, curr_idx, is_table)
        _apply_amount_highlighting(ws_out, curr_idx, row["income"], row["expense"], is_table)
        cell = ws_out.cell(curr_idx, hyperlink_source_col)
        if isinstance(cell, Cell):
            apply_cell_hyperlink(
                cell, row.get("source_path"), row.get("source_sheet"), row.get("source_row")
            )

    _apply_column_widths(ws_out, column_widths)
    _write_rsch_total_row(ws_out, template_ws, headers, style_layout, is_table)


def _prepare_rsch_template(
    template_path: Optional[Path], issues_sink: Optional[List[str]]
) -> Workbook:
    template_to_use = Path(template_path) if template_path else DEFAULT_RSCH_TEMPLATE_PATH
    if path_exists_with_timeout(template_to_use):
        return openpyxl.load_workbook(template_to_use)
    if template_path is not None:
        raise FileNotFoundError(f"Не найден шаблон РСЧ: {template_to_use}")
    warning = f"Шаблон РСЧ не найден: {template_to_use}. Используется встроенный шаблон."
    logger.warning(warning)
    if issues_sink is not None:
        issues_sink.append(warning)
    return _create_builtin_template_workbook()


def _collect_all_source_rows(
    source_paths: Sequence[Path],
    target_date: Optional[date],
    start_date: Optional[date],
    end_date: Optional[date],
    issues_sink: Optional[List[str]],
    drive_letters: tuple[str, ...],
    on_progress: Optional[Callable[[float], None]],
    on_current_file: Optional[Callable[[str, int, int], None]],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    issues: List[str] = []
    total_sources = len(source_paths)

    if on_progress is not None:
        on_progress(0.0)

    for i, src_path in enumerate(source_paths):
        if on_current_file is not None:
            on_current_file(src_path.name, i, total_sources)
        rows.extend(
            _collect_rows_from_workbook(
                src_path,
                target_date,
                issues,
                start_date=start_date,
                end_date=end_date,
                drive_letters=drive_letters,
            )
        )
        if on_progress is not None and total_sources:
            on_progress(((i + 1) / total_sources) * 80.0)

    if on_current_file is not None and total_sources:
        on_current_file("сборка листов", total_sources, total_sources)
    if on_progress is not None:
        on_progress(85.0)

    if issues_sink is not None:
        issues_sink.extend(issues)

    if issues:
        logger.warning(
            "РСЧ: обнаружены проблемы в листах (%s). Сборка продолжена по валидным листам.",
            len(issues),
        )
        if not rows:
            preview = "; ".join(issues[:3])
            if len(issues) > 3:
                preview += " ..."
            raise RuntimeError(
                f"РСЧ: не удалось собрать строки из выбранных файлов. Проблемы: {preview}"
            )

    return rows


def _write_output_sheets(
    wb_out: Workbook,
    template_ws: Worksheet,
    rows: List[Dict[str, Any]],
    target_date: Optional[date],
    start_date: Optional[date],
    end_date: Optional[date],
) -> None:
    use_period = start_date is not None and end_date is not None
    if use_period and rows:
        rows_by_date: Dict[date, List[Dict[str, Any]]] = {}
        for row in rows:
            rows_by_date.setdefault(row["date"], []).append(row)
        sorted_dates = sorted(rows_by_date)
        for idx, row_date in enumerate(sorted_dates, start=1):
            _write_rsch_sheet(
                wb_out,
                template_ws,
                row_date.strftime("%d.%m.%Y"),
                rows_by_date[row_date],
                first_sheet=idx == 1,
            )
        sorted_all_rows = sorted(rows, key=lambda r: r["date"])
        _write_rsch_sheet(
            wb_out,
            template_ws,
            "Период",
            sorted_all_rows,
            first_sheet=False,
            is_table=True,
        )
    else:
        sheet_date = target_date or start_date
        sheet_name = sheet_date.strftime("%d.%m.%Y") if sheet_date else template_ws.title
        _write_rsch_sheet(
            wb_out,
            template_ws,
            sheet_name,
            rows,
            first_sheet=True,
        )


def build_rsch_report(
    source_path: Path | str | Sequence[Path | str],
    output_path: Path,
    *,
    target_date: Optional[date] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    template_path: Optional[Path] = None,
    issues_sink: Optional[List[str]] = None,
    drive_letters: tuple[str, ...] = ("Q", "Z"),
    on_progress: Optional[Callable[[float], None]] = None,
    on_current_file: Optional[Callable[[str, int, int], None]] = None,
) -> int:
    source_paths = _normalize_source_paths(source_path)
    output_path = Path(output_path)

    if not is_file_writable(str(output_path)):
        raise PermissionError(
            f"Файл {output_path.name} открыт в другой программе (например, Excel) или заблокирован. Закройте его и повторите попытку."
        )

    if target_date is None and start_date is None:
        raise ValueError("build_rsch_report: требуется target_date или start_date")

    if not source_paths:
        raise ValueError("Не выбраны файлы РСЧ")
    for src_path in source_paths:
        if not path_exists_with_timeout(src_path):
            raise FileNotFoundError(f"Не найден файл РСЧ: {src_path}")

    wb_template = _prepare_rsch_template(template_path, issues_sink)
    template_ws = wb_template[wb_template.sheetnames[0]]

    try:
        rows = _collect_all_source_rows(
            source_paths,
            target_date,
            start_date,
            end_date,
            issues_sink,
            drive_letters,
            on_progress,
            on_current_file,
        )
        if not rows:
            logger.info(
                "RSC report skipped: no rows matched requested date/range (output=%s, sources=%s)",
                output_path,
                len(source_paths),
            )
            return 0

        wb_out = Workbook()
        try:
            _write_output_sheets(wb_out, template_ws, rows, target_date, start_date, end_date)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            backup_existing_excel_output(output_path)
            atomic_save_workbook(wb_out, output_path)
            if on_progress is not None:
                on_progress(95.0)
        finally:
            try:
                wb_out.close()
            except Exception:
                logger.debug("Failed to close RSCH output workbook", exc_info=True)

        logger.info(
            "RSC report generated: %s (rows=%s, sources=%s)",
            output_path,
            len(rows),
            len(source_paths),
        )
        return len(rows)
    finally:
        try:
            wb_template.close()
        except Exception:
            logger.debug("Failed to close RSCH template workbook", exc_info=True)
