"""Deep Excel Report Generation Engine.

Encapsulates openpyxl workbook creation, Swiss Financial styling,
formula injection sanitization, versioned backups, and atomic lock fallback.
"""

from __future__ import annotations

from datetime import datetime
import logging
import os
from pathlib import Path
import time
from typing import Any, Optional, Sequence

import openpyxl
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from core.domain.normalization import parse_decimal
from core.infra.excel_backup import backup_existing_excel_output
from core.infra.excel_safety import excel_safe_text
from core.infra.excel.spec import (
    CellStyleKind,
    ExportOptions,
    ExportResult,
    ReportCell,
    ReportSheetSpec,
)
from core.infra.excel.styles import (
    apply_cell_style,
    apply_header_cell_style,
    apply_total_row_cell_style,
)

logger = logging.getLogger("ExcelReportWriter")


class FileLockCollisionError(Exception):
    """Raised when target Excel file is locked and lock collision raising is requested."""

    def __init__(self, target_path: Path, alternative_path: Path) -> None:
        self.target_path = target_path
        self.alternative_path = alternative_path
        super().__init__(
            f"Файл '{target_path.name}' заблокирован другим процессом. "
            f"Закройте файл или сохраните под именем '{alternative_path.name}'."
        )


def _resolve_total_columns(total_columns: Sequence[int], num_cols: int) -> set[int]:
    """Resolve total column indices into 1-based openpyxl column coordinates.

    Supports 0-based Python sequence indexing (0 .. num_cols - 1) as standard,
    while gracefully accepting 1-based coordinates (1 .. num_cols).
    """
    if not total_columns or num_cols <= 0:
        return set()

    if any(c == 0 for c in total_columns):
        return {c + 1 for c in total_columns if 0 <= c < num_cols}

    if max(total_columns) > num_cols - 1 and min(total_columns) >= 1:
        return {c for c in total_columns if 1 <= c <= num_cols}

    return {c + 1 for c in total_columns if 0 <= c < num_cols}


def _auto_adjust_columns(ws: Worksheet) -> None:
    """Adjust column widths based on cell text lengths with safety boundaries."""
    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        sample_rows = min(50, ws.max_row)
        for row in ws.iter_rows(min_row=1, max_row=sample_rows, values_only=True):
            val = row[col_idx - 1]
            if val is not None:
                max_len = max(max_len, len(str(val)))
        if ws.max_row > sample_rows:
            tail = ws.cell(ws.max_row, col_idx).value
            if tail is not None:
                max_len = max(max_len, len(str(tail)))
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 65)


class ExcelReportWriter:
    """Deep report generator encapsulating openpyxl workbook creation and styling."""

    def write_workbook(
        self,
        target_path: Path | str,
        sheets: Sequence[ReportSheetSpec],
        options: Optional[ExportOptions] = None,
    ) -> ExportResult:
        """Write a complete multi-sheet report with Swiss Financial styling and atomic save."""
        opts = options or ExportOptions()
        wb = openpyxl.Workbook()

        total_rows_written = 0
        for sheet_idx, sheet_spec in enumerate(sheets):
            ws: Worksheet
            active_sheet = wb.active
            if sheet_idx == 0 and isinstance(active_sheet, Worksheet):
                ws = active_sheet
            else:
                ws = wb.create_sheet(title=sheet_spec.name)
            ws.title = sheet_spec.name

            if sheet_spec.tab_color:
                ws.sheet_properties.tabColor = sheet_spec.tab_color.lstrip("#")

            rows_in_sheet = self._populate_sheet(ws, sheet_spec, opts)
            total_rows_written += rows_in_sheet

        return self._save_workbook_atomic(
            wb=wb,
            target_path=target_path,
            options=opts,
            rows_written=total_rows_written,
            raise_on_lock=False,
        )

    def save_workbook(
        self,
        workbook: openpyxl.Workbook,
        target_path: Path | str,
        options: Optional[ExportOptions] = None,
        *,
        raise_on_lock: bool = False,
    ) -> ExportResult:
        """Atomically persist an existing openpyxl workbook with backups and lock handling."""
        opts = options or ExportOptions()
        return self._save_workbook_atomic(
            wb=workbook,
            target_path=target_path,
            options=opts,
            rows_written=0,
            raise_on_lock=raise_on_lock,
        )

    def _populate_sheet(
        self,
        ws: Worksheet,
        spec: ReportSheetSpec,
        opts: ExportOptions,
    ) -> int:
        current_row = 1

        if spec.headers:
            for col_idx, header_text in enumerate(spec.headers, start=1):
                cell = ws.cell(row=current_row, column=col_idx)
                cell.value = excel_safe_text(header_text)
                apply_header_cell_style(cell)
            current_row += 1

            if opts.freeze_panes:
                ws.freeze_panes = "A2"

        data_rows_written = 0
        for row_idx, row_items in enumerate(spec.rows):
            is_odd = row_idx % 2 == 1
            for col_idx, item in enumerate(row_items, start=1):
                cell = ws.cell(row=current_row, column=col_idx)
                self._write_and_style_cell(cell, item, is_odd)
            current_row += 1
            data_rows_written += 1

        num_cols = max(
            len(spec.headers),
            max((len(r) for r in spec.rows), default=0),
        )

        if spec.total_columns and num_cols > 0:
            self._write_total_row(ws, current_row, spec, num_cols)

        if opts.auto_fit_columns and ws.max_column > 0:
            _auto_adjust_columns(ws)

        return data_rows_written

    def _write_and_style_cell(
        self,
        cell: Any,
        item: ReportCell | Any,
        is_odd: bool,
    ) -> None:
        if isinstance(item, ReportCell):
            cell_spec = item
        else:
            cell_spec = ReportCell(value=item)

        raw_val = cell_spec.value
        style = cell_spec.style
        custom_fmt = cell_spec.number_format

        val: Any
        if style == CellStyleKind.CURRENCY:
            if raw_val is not None and str(raw_val).strip() != "":
                val = float(parse_decimal(raw_val, quantize_cents=True, default_zero=True))
            else:
                val = None
        elif style == CellStyleKind.NUMBER:
            if raw_val is not None and str(raw_val).strip() != "":
                parsed = parse_decimal(raw_val, quantize_cents=False, default_zero=True)
                val = int(parsed) if parsed == parsed.to_integral() else float(parsed)
            else:
                val = None
        elif style == CellStyleKind.PERCENT:
            if raw_val is not None and str(raw_val).strip() != "":
                if isinstance(raw_val, (int, float)):
                    val = float(raw_val)
                elif isinstance(raw_val, str) and "%" in raw_val:
                    val = (
                        float(parse_decimal(raw_val, quantize_cents=False, default_zero=True))
                        / 100.0
                    )
                else:
                    val = float(parse_decimal(raw_val, quantize_cents=False, default_zero=True))
            else:
                val = None
        elif isinstance(raw_val, str):
            val = excel_safe_text(raw_val)
        else:
            val = raw_val

        cell.value = val
        apply_cell_style(
            cell,
            style_kind=style,
            is_odd_row=is_odd,
            custom_format=custom_fmt,
            hyperlink=cell_spec.hyperlink,
        )

    def _write_total_row(
        self,
        ws: Worksheet,
        total_row_idx: int,
        spec: ReportSheetSpec,
        num_cols: int,
    ) -> None:
        total_cols = _resolve_total_columns(spec.total_columns, num_cols)
        first_data_row = 2 if spec.headers else 1
        last_data_row = total_row_idx - 1

        for c in range(1, num_cols + 1):
            cell = ws.cell(row=total_row_idx, column=c)
            if c in total_cols:
                col_letter = get_column_letter(c)
                if last_data_row >= first_data_row:
                    cell.value = f"=SUM({col_letter}{first_data_row}:{col_letter}{last_data_row})"
                else:
                    cell.value = 0
                apply_total_row_cell_style(cell, is_formula=True)
            else:
                cell.value = "ИТОГО:" if c == 1 else None
                apply_total_row_cell_style(cell, is_formula=False)

    def _save_workbook_atomic(
        self,
        wb: openpyxl.Workbook,
        target_path: Path | str,
        options: ExportOptions,
        rows_written: int,
        raise_on_lock: bool,
    ) -> ExportResult:
        target = Path(target_path).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)

        backup_path: Optional[Path] = None
        if options.create_backup and target.exists() and target.is_file():
            backup_path = backup_existing_excel_output(
                output_path=target,
                backup_root=options.backup_root,
                keep=options.keep_backups,
            )

        if not options.atomic_replace:
            return self._save_direct(wb, target, rows_written, backup_path, raise_on_lock)

        pid = os.getpid()
        temp_file = target.with_name(f".~tmp_{target.name}_{pid}")

        try:
            wb.save(temp_file)
        except Exception as exc:
            if temp_file.exists():
                temp_file.unlink(missing_ok=True)
            logger.error("Failed to write temporary workbook %s: %s", temp_file, exc, exc_info=True)
            raise

        replaced = False
        retries = max(0, options.max_retries_on_lock)
        last_lock_err: Optional[Exception] = None

        for attempt in range(retries + 1):
            try:
                os.replace(temp_file, target)
                replaced = True
                break
            except (PermissionError, OSError) as pe:
                last_lock_err = pe
                if attempt < retries:
                    time.sleep(0.05)
                    continue

        if replaced:
            return ExportResult(
                success=True,
                output_path=target,
                rows_written=rows_written,
                backup_path=backup_path,
                warning=None,
            )

        # Lock collision handling
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        alt_path = target.with_name(f"{target.stem}_{stamp}{target.suffix}")
        if alt_path.exists():
            alt_path = target.with_name(
                f"{target.stem}_{stamp}_{datetime.now().microsecond}{target.suffix}"
            )

        try:
            os.replace(temp_file, alt_path)
        except Exception:
            wb.save(alt_path)
        finally:
            if temp_file.exists():
                temp_file.unlink(missing_ok=True)

        if raise_on_lock:
            raise FileLockCollisionError(target, alt_path) from last_lock_err

        warning_msg = (
            f"Файл '{target.name}' заблокирован другим процессом. "
            f"Отчет успешно сохранен под именем '{alt_path.name}'."
        )
        logger.warning(warning_msg)

        return ExportResult(
            success=True,
            output_path=alt_path,
            rows_written=rows_written,
            backup_path=backup_path,
            warning=warning_msg,
        )

    def _save_direct(
        self,
        wb: openpyxl.Workbook,
        target: Path,
        rows_written: int,
        backup_path: Optional[Path],
        raise_on_lock: bool,
    ) -> ExportResult:
        try:
            wb.save(target)
            return ExportResult(
                success=True,
                output_path=target,
                rows_written=rows_written,
                backup_path=backup_path,
                warning=None,
            )
        except (PermissionError, OSError) as pe:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            alt_path = target.with_name(f"{target.stem}_{stamp}{target.suffix}")
            if alt_path.exists():
                alt_path = target.with_name(
                    f"{target.stem}_{stamp}_{datetime.now().microsecond}{target.suffix}"
                )

            wb.save(alt_path)

            if raise_on_lock:
                raise FileLockCollisionError(target, alt_path) from pe

            warning_msg = (
                f"Файл '{target.name}' заблокирован другим процессом. "
                f"Отчет успешно сохранен под именем '{alt_path.name}'."
            )
            logger.warning(warning_msg)
            return ExportResult(
                success=True,
                output_path=alt_path,
                rows_written=rows_written,
                backup_path=backup_path,
                warning=warning_msg,
            )


__all__ = [
    "ExcelReportWriter",
    "FileLockCollisionError",
]
