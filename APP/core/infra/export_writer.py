import os
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
import openpyxl
from openpyxl.styles import PatternFill
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.cell.cell import Cell
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet
from core.domain import IExporter

# Import directly from utils to avoid the circular import through
# core.infra.__init__ (which re-exports this symbol but is itself
# mid-initialisation when export_writer is first loaded).
from core.infra.utils import is_file_writable
from core.infra.excel_backup import backup_existing_excel_output, resolve_excel_backup_keep
from core.infra.export_formatting import ExcelStyles
from core.infra.export_formatting import (
    detect_header_columns,
    apply_cell_styling,
    build_total_row,
    auto_adjust_columns,
)
from core.infra.excel_hyperlinks import apply_cell_hyperlink
from core.infra.excel_safety import excel_safe_text
from core.infra.export_helpers import (
    BORIS_HEADERS,
    DEFAULT_HEADERS,
    IVAN_HEADERS,
    _CURATOR_HEADERS,
    get_row_values as _get_row_values,
    reorder_workbook_sheets as _reorder_workbook_sheets,
    atomic_replace_file as _atomic_replace_file,
    group_rows_by_valid_date as _group_rows_by_valid_date,
)

__all__ = [
    "BORIS_HEADERS",
    "DEFAULT_HEADERS",
    "IVAN_HEADERS",
    "MasterWriter",
    "ExportPreflightError",
]

logger = logging.getLogger(__name__)


class ExportPreflightError(RuntimeError):
    pass


def _safe_text(value: Any) -> Any:
    return excel_safe_text(value)


def preflight_output_path(path: Path) -> None:
    output_path = Path(path)
    if not output_path.parent.exists():
        raise ExportPreflightError(f"Output directory does not exist: {output_path.parent}")
    if not os.access(output_path.parent, os.W_OK):
        raise ExportPreflightError(f"Output directory is not writable: {output_path.parent}")


# Note [misc ignore]: dual module identity (APP.core.* vs core.*) makes mypy
# see the interface as Any; subclassing is correct at runtime.
class MasterWriter(IExporter):
    def __init__(self, config: Dict[str, Any], config_path: str = ""):
        self.config = config
        self.config_dir = Path(config_path).parent if config_path else Path.cwd()
        logic_cfg = config.get("logic", {}) if isinstance(config, dict) else {}
        self.return_keywords = [
            str(v).lower() for v in logic_cfg.get("return_keywords", ["возврат"])
        ]
        p = config.get("paths", {}) if isinstance(config, dict) else getattr(config, "paths", {})
        master = p.get("master_file", "Master_Report.xlsx")
        master_path = Path(master)
        if not master_path.is_absolute():
            master_path = self.config_dir / master_path
        self.master_path = str(master_path)
        self.st = ExcelStyles()

    def _apply_header_style(self, ws: Worksheet, row_idx: int = 1) -> None:
        for cell in ws[row_idx]:
            cell.fill, cell.font, cell.alignment, cell.border = (
                self.st.fill_header,
                self.st.font_header,
                self.st.align_center,
                self.st.border_thin,
            )

    def _get_workbook(self, path: Optional[str] = None) -> Optional[Workbook]:
        path_abs = os.path.abspath(path or self.master_path)
        if os.path.exists(path_abs):
            try:
                loaded: Workbook = openpyxl.load_workbook(path_abs)
                return loaded
            except (OSError, InvalidFileException) as e:
                logger.error("Failed to open workbook %s: %s", path_abs, e)
                return None
        wb = openpyxl.Workbook()
        if "Sheet" in wb.sheetnames:
            wb.remove(wb["Sheet"])
        return wb

    def _save_workbook(self, wb: Workbook, path: Optional[str] = None) -> bool:
        try:
            return self._save_workbook_inner(wb, path)
        finally:
            try:
                wb.close()
            except Exception:
                logger.debug("Failed to close workbook during save", exc_info=True)

    def _save_workbook_inner(self, wb: Workbook, path: Optional[str] = None) -> bool:
        _reorder_workbook_sheets(wb)

        path_abs = os.path.abspath(path or self.master_path)
        try:
            Path(path_abs).parent.mkdir(parents=True, exist_ok=True)
        except PermissionError as e:
            logger.error(f"Не удалось создать папку для отчёта (нет доступа): {path_abs} | {e}")
            return False

        preflight_output_path(Path(path_abs))
        if os.path.exists(path_abs):
            backup_cfg = self.config.get("backup", {}) if isinstance(self.config, dict) else {}
            paths_cfg = self.config.get("paths", {}) if isinstance(self.config, dict) else {}
            backup_root_val = paths_cfg.get("archive_dir")
            backup_root = Path(backup_root_val) if backup_root_val else None
            if backup_root and not backup_root.is_absolute():
                backup_root = self.config_dir / backup_root
            backup_keep = resolve_excel_backup_keep(backup_cfg.get("excel_keep"))
            try:
                backup_existing_excel_output(path_abs, backup_root, keep=backup_keep)
            except Exception as e:
                logger.error("Could not create backup before overwriting %s: %s", path_abs, e)
                return False

        tmp = path_abs + ".tmp"
        if os.name == "nt" and len(tmp) > 250:
            tmp = "\\\\?\\" + tmp
            path_abs = "\\\\?\\" + path_abs

        try:
            wb.save(tmp)
            return _atomic_replace_file(tmp, path_abs, path or self.master_path)
        except Exception as e:
            logger.error(f"Save failed: {e}")
            return False

    def _auto_adjust(self, ws: Worksheet) -> None:
        auto_adjust_columns(ws)

    def _append_grouped_rows(
        self,
        ws: Worksheet,
        rows: List[Dict[str, Any]],
        curator: Optional[str],
    ) -> tuple[Dict[int, Dict[str, Any]], Dict[int, int]]:
        from collections import OrderedDict
        from openpyxl.styles import Border as _Border, Side as _Side

        warning_rows: Dict[int, Dict[str, Any]] = {}
        row_to_data_idx: Dict[int, int] = {}
        grouped: OrderedDict[Any, Any] = OrderedDict()

        for r in rows:
            emp = str(
                r.get("Сотрудник", r.get("Источник", ""))
                if curator == "ivan"
                else r.get("Источник", "")
            ).strip()
            grouped.setdefault(emp, []).append(r)

        row_index_by_id = {id(r): i for i, r in enumerate(rows)}
        med = _Side(style="medium", color="000000")
        border_med = _Border(left=med, right=med, top=med, bottom=med)
        fill_grouped = PatternFill("solid", fgColor="D9E1F2")

        for emp_name, emp_rows in grouped.items():
            header_row_num = ws.max_row + 1
            ws.append([_safe_text(emp_name)] + [None] * (ws.max_column - 1))
            header_cell = ws.cell(header_row_num, 1)
            header_cell.font = self.st.font_bold
            header_cell.fill = fill_grouped
            header_cell.border = border_med

            for c in range(2, ws.max_column + 1):
                ws.cell(header_row_num, c).fill = fill_grouped
                ws.cell(header_row_num, c).border = border_med

            for r in emp_rows:
                warning_kind = r.get("_template_warning_kind")
                suppress = curator in {"boris", "ivan"} and warning_kind in {
                    "hard_structure",
                    "soft_structure",
                }
                if r.get("is_template_warning") and not suppress:
                    warning_rows[ws.max_row + 1] = {
                        "kind": warning_kind,
                        "reason": r.get("_template_warning_reason"),
                    }
                ws.append(_get_row_values(r, curator))
                data_row = ws.max_row
                data_idx = row_index_by_id.get(id(r), -1)
                if data_idx >= 0:
                    row_to_data_idx[data_row] = data_idx
                cell = ws.cell(ws.max_row, 1)
                if isinstance(cell, Cell):
                    apply_cell_hyperlink(
                        cell,
                        r.get("_source_file_path"),
                        r.get("_source_sheet_name"),
                        r.get("_source_row_index"),
                    )

        return warning_rows, row_to_data_idx

    def _append_flat_rows(
        self,
        ws: Worksheet,
        rows: List[Dict[str, Any]],
        curator: Optional[str],
    ) -> tuple[Dict[int, Dict[str, Any]], Dict[int, int]]:
        warning_rows: Dict[int, Dict[str, Any]] = {}
        row_to_data_idx: Dict[int, int] = {}

        for i, r in enumerate(rows):
            warning_kind = r.get("_template_warning_kind")
            suppress = curator in {"boris", "ivan"} and warning_kind in {
                "hard_structure",
                "soft_structure",
            }
            if r.get("is_template_warning") and not suppress:
                warning_rows[ws.max_row + 1] = {
                    "kind": warning_kind,
                    "reason": r.get("_template_warning_reason"),
                }
            ws.append(_get_row_values(r, curator))
            data_row = ws.max_row
            row_to_data_idx[data_row] = i
            cell = ws.cell(ws.max_row, 1)
            if isinstance(cell, Cell):
                apply_cell_hyperlink(
                    cell,
                    r.get("_source_file_path"),
                    r.get("_source_sheet_name"),
                    r.get("_source_row_index"),
                )

        return warning_rows, row_to_data_idx

    def _append_data_rows(
        self,
        ws: Worksheet,
        date: datetime,
        rows: List[Dict[str, Any]],
        curator: Optional[str] = None,
    ) -> tuple[Dict[int, Dict[str, Any]], Dict[int, int]]:
        if curator in ("boris", "ivan"):
            return self._append_grouped_rows(ws, rows, curator)
        return self._append_flat_rows(ws, rows, curator)

    def _write_template_errors_sheet(
        self, wb: Workbook, template_errors: List[Dict[str, Any]]
    ) -> None:
        sheet_name = "ОШИБКИ ШАБЛОНА"
        if sheet_name in wb.sheetnames:
            del wb[sheet_name]
        # Template errors are stored in DB/session metadata only.
        # Do not render a separate workbook sheet.
        return

    def write_daily_data(
        self,
        date: datetime,
        rows: List[Dict[str, Any]],
        wb: Optional[Workbook] = None,
        sh_name_override: Optional[str] = None,
        curator: Optional[str] = None,
        headers: Optional[List[str]] = None,
    ) -> None:
        should_save = False
        owns_wb = False
        if wb is None:
            wb = self._get_workbook()
            if wb is None:
                # Повреждённый/нечитаемый существующий файл не должен
                # оборачиваться в AssertionError — даём понятную ошибку.
                raise ExportPreflightError(
                    f"Не удалось открыть рабочую книгу Master-отчёта: "
                    f"{self.master_path}. Проверьте, что файл не повреждён "
                    f"и не открыт в Excel."
                )
            owns_wb = True
            should_save = True

        try:
            sh_name = sh_name_override or date.strftime("%d.%m.%Y")
            if sh_name in wb.sheetnames:
                del wb[sh_name]
            ws = wb.create_sheet(sh_name)
            # Make the newly created sheet active so wb.active access works as expected
            wb.active = wb.sheetnames.index(sh_name)

            # Select headers: explicit override → per-curator → default.
            # This ensures Boris/Ivan get headers matching their row
            # builders (different column counts and orderings).
            effective_headers = headers
            if effective_headers is None and curator in _CURATOR_HEADERS:
                effective_headers = _CURATOR_HEADERS[curator]
            ws.append(effective_headers or DEFAULT_HEADERS)
            self._apply_header_style(ws)
            ws.freeze_panes = "A2"

            warning_rows, row_to_data_idx = self._append_data_rows(ws, date, rows, curator=curator)

            cols, num_indices, percent_broker_cols = detect_header_columns(ws)

            apply_cell_styling(
                ws,
                rows,
                warning_rows,
                cols,
                num_indices,
                percent_broker_cols,
                self.st,
                self.return_keywords,
                row_to_data_idx=row_to_data_idx,
            )

            build_total_row(ws, num_indices, self.st)

            self._auto_adjust(ws)
            if should_save:
                if not self._save_workbook(wb):
                    logger.error("Failed to save workbook in write_daily_data()")
        finally:
            # When we opened the workbook ourselves, guarantee it is
            # closed even if an exception aborted the build before the
            # save branch ran (otherwise the handle stays locked and a
            # retry hits "file is busy" on Windows).
            if owns_wb:
                try:
                    wb.close()
                except Exception:
                    logger.debug("Failed to close owned workbook", exc_info=True)

    def write_empty_daily_report(
        self,
        path: Path,
        date: datetime,
        curator: Optional[str] = None,
        curator_config: Optional[Dict[str, Any]] = None,
    ) -> bool:
        headers: Optional[List[str]] = None
        if curator_config and "headers" in curator_config:
            headers = curator_config["headers"]
        wb = self._get_workbook(path=str(path))
        if wb is None:
            return False
        try:
            self.write_daily_data(
                date,
                [],
                wb=wb,
                curator=curator,
                headers=headers,
            )
            return self._save_workbook(wb, path=str(path))
        finally:
            # _save_workbook closes wb on success; close explicitly on the
            # error path so a failed empty-report build doesn't leave the
            # file handle locked.
            try:
                wb.close()
            except Exception:
                logger.debug("Failed to close empty daily report workbook", exc_info=True)

    def write_report(
        self,
        data: List[Dict[str, Any]],
        path: Path,
        template_errors: Optional[List[Dict[str, Any]]] = None,
        curator: Optional[str] = None,
        curator_config: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not is_file_writable(str(path)):
            logger.error(
                f"Файл занят: {os.path.abspath(str(path))}. Закройте его в Excel перед началом!"
            )
            return False

        headers: Optional[List[str]] = None
        if curator_config and "headers" in curator_config:
            headers = curator_config["headers"]

        try:
            dbd = _group_rows_by_valid_date(data, str(path))
            if not dbd:
                logger.error("Write error: no valid dated rows after temporal filtering")
                return False

            wb = self._get_workbook(path=str(path))
            if wb is None:
                return False
            try:
                def _date_sort_key(date_key: str) -> tuple[int, int, int, int, str]:
                    try:
                        parsed_dt = datetime.strptime(date_key, "%d.%m.%Y")
                        return (0, parsed_dt.year, parsed_dt.month, parsed_dt.day, date_key)
                    except ValueError:
                        return (1, 9999, 99, 99, date_key)

                for d_str, rows in sorted(dbd.items(), key=lambda kv: _date_sort_key(kv[0])):
                    try:
                        dt = datetime.strptime(d_str, "%d.%m.%Y")
                        self.write_daily_data(
                            dt,
                            rows,
                            wb=wb,
                            curator=curator,
                            headers=headers,
                        )
                    except Exception as e:
                        logger.error(f"Date error {d_str}: {e}")
                self._write_template_errors_sheet(wb, template_errors or [])
                return self._save_workbook(wb, path=str(path))
            finally:
                try:
                    wb.close()
                except Exception:
                    logger.debug("Failed to close report workbook", exc_info=True)
        except Exception as e:
            logger.error(f"Write error: {e}")
            return False
