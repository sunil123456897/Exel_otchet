"""Export, sheet-building, and context helpers for ConsolidationEngine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import threading
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, cast

from core.app.curator_paths import (
    filter_employees_for_curator,
    get_curator_config,
    get_enabled_curator_employee_keys,
    is_report_writable,
    resolve_report_path,
)
from core.app.message_formatting import normalize_consolidation_dates
from core.domain.data_loss_log import record_loss
from core.infra.excel import ExcelReportWriter, ExportOptions, ReportSheetSpec
from core.infra.export_helpers import (
    DEFAULT_HEADERS,
    _CURATOR_HEADERS,
    get_row_values,
    group_rows_by_valid_date,
)
from core.infra.utils import is_file_writable

_CURRENCY_COLS = frozenset(
    {
        "Приход",
        "Расход",
        "ИТОГ",
        "ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ",
        "посредник 1(кэш)",
        "посредник 2",
        "Посредник 2 (сумма)",
        "сумма платежа ПРИХОД",
        "сумма платежа РАСХОД",
    }
)


@dataclass(frozen=True)
class PreparedConsolidationContext:
    """Resolved runtime parameters and employee map for a consolidation run."""

    session_type: str
    eff_target: Optional[str]
    eff_start: Optional[str]
    eff_end: Optional[str]
    output_path: Path
    curator_config: Optional[Dict[str, Any]]
    employees_map: Dict[str, List[Dict[str, Any]]]


def date_sort_key(date_key: str) -> tuple[int, int, int, int, str]:
    """Return chronological sort key for DD.MM.YYYY sheet titles."""
    try:
        dt = datetime.strptime(date_key, "%d.%m.%Y")
        return (0, dt.year, dt.month, dt.day, date_key)
    except ValueError:
        return (1, 9999, 99, 99, date_key)


def is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
    """Return True if cooperative cancellation has been triggered."""
    return cancel_event is not None and cancel_event.is_set()


def resolve_period_dates(
    target_date: str,
    period_mode: str,
    start_date: Optional[str],
    end_date: Optional[str],
) -> tuple[str, Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Resolve session type and normalized target/start/end date strings."""
    mode = (period_mode or "day").lower()
    try:
        if mode in ("month", "monthly"):
            if start_date and end_date:
                t, s, e, err, _ = normalize_consolidation_dates(None, start_date, end_date)
                return "monthly", t, s, e, err
            t, s, e, err, _ = normalize_consolidation_dates(target_date, None, None)
            return "monthly", t, s, e, err
        if mode in ("all_dates", "all"):
            return "all_dates", None, None, None, None
        t, s, e, err, _ = normalize_consolidation_dates(target_date, None, None)
        return "daily", t, s, e, err
    except (ValueError, Exception) as exc:
        return "daily", None, None, None, f"Неверный формат даты: {exc}"


def resolve_curator_config(
    config_controller: Any,
    discovery: Any,
    curator: Optional[str],
) -> tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Return (curator_config, full_config) resolved from controller or discovery."""
    cfg: Dict[str, Any] = {}
    if config_controller is not None:
        cfg = getattr(config_controller, "config", {}) or {}
    elif discovery is not None and hasattr(discovery, "config_controller"):
        cfg = getattr(discovery.config_controller, "config", {}) or {}
    curator_cfg = get_curator_config(cfg, curator) if cfg else None
    return curator_cfg, cfg


def resolve_employee_map(
    employee_map: Optional[Mapping[str, Sequence[Any]]],
    discovery: Any,
    curator_config: Optional[Dict[str, Any]],
    config: Dict[str, Any],
) -> Dict[str, List[Dict[str, Any]]]:
    """Normalize explicit employee_map or discover files filtered by curator."""
    if employee_map is not None:
        res: Dict[str, List[Dict[str, Any]]] = {}
        for emp, paths in employee_map.items():
            metas: List[Dict[str, Any]] = [
                dict(p) if isinstance(p, dict) else {"path": str(p), "name": Path(str(p)).name}
                for p in paths
            ]
            res[str(emp)] = metas
        return res

    if discovery is not None and hasattr(discovery, "get_employees_map"):
        discovered = discovery.get_employees_map(allow_network_scan=True)
        if config:
            return filter_employees_for_curator(
                discovered,
                curator_config,
                get_enabled_curator_employee_keys(config),
            )
        return cast(Dict[str, List[Dict[str, Any]]], discovered)

    return {}


def resolve_target_path(
    output_path: Optional[Path],
    curator: Optional[str],
    config_controller: Any,
    curator_config: Optional[Dict[str, Any]],
) -> Path:
    """Resolve output workbook path for explicit override or curator config."""
    if output_path is not None:
        return Path(output_path)
    if config_controller is not None:
        return resolve_report_path(config_controller, curator_config)
    return Path(f"Master_Report_{curator or 'general'}.xlsx")


def check_report_writable(
    output_path: Path,
    config_controller: Any,
    curator_config: Optional[Dict[str, Any]],
    *,
    is_file_writable_fn: Callable[[str], bool] = is_file_writable,
) -> bool:
    """Check whether destination Master/curator report is writable."""
    if config_controller is not None and not is_report_writable(config_controller, curator_config):
        return False
    if output_path.exists() and not is_file_writable_fn(str(output_path)):
        return False
    return True


def audit_unmapped_rows(
    rows: Sequence[Dict[str, Any]],
    template_errors: Sequence[Dict[str, Any]],
    source_path: Path,
    *,
    record_loss_fn: Callable[..., Any] = record_loss,
) -> int:
    """Record data-loss entries for rows missing employee/customer and template errors."""
    unmapped_count = 0
    for row in rows:
        emp = row.get("Сотрудник") or row.get("Источник")
        company = row.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)") or row.get("Компания")
        if not emp or not company or company in ("Не указано", "Unknown", ""):
            unmapped_count += 1
            record_loss_fn(
                source=str(source_path),
                kind="unmapped_row",
                reason="Строка без привязки сотрудника или заказчика",
                original_value=str(row),
            )
    for err in template_errors:
        unmapped_count += 1
        record_loss_fn(
            source=str(err.get("path") or source_path),
            kind="template_error",
            reason=str(err.get("error") or "Ошибка шаблона"),
            original_value=str(err),
        )
    return unmapped_count


def build_consolidation_sheets(
    data: Sequence[Dict[str, Any]],
    target_date: str,
    curator: Optional[str],
    template_errors: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[ReportSheetSpec]:
    """Build chronologically ordered workbook sheets with 0-based monetary total columns."""
    headers = list(_CURATOR_HEADERS.get(curator or "", DEFAULT_HEADERS))
    total_cols = [i for i, h in enumerate(headers, start=0) if h in _CURRENCY_COLS]

    grouped = group_rows_by_valid_date(list(data), "output")
    sheets: List[ReportSheetSpec] = []
    if not grouped:
        rows = [get_row_values(r, curator=curator) for r in data]
        sheet_name = target_date if (target_date and target_date != "all") else "СВОД"
        sheets.append(
            ReportSheetSpec(
                name=sheet_name,
                headers=headers,
                rows=rows,
                total_columns=total_cols,
            )
        )
    else:
        for date_str, group_rows in sorted(grouped.items(), key=lambda kv: date_sort_key(kv[0])):
            rows = [get_row_values(r, curator=curator) for r in group_rows]
            sheets.append(
                ReportSheetSpec(
                    name=date_str,
                    headers=headers,
                    rows=rows,
                    total_columns=total_cols,
                )
            )

    if template_errors:
        err_headers = ["Файл", "Ошибка", "Тип"]
        err_rows = [
            [
                str(e.get("path") or ""),
                str(e.get("error") or ""),
                str(e.get("error_type") or ""),
            ]
            for e in template_errors
        ]
        sheets.append(
            ReportSheetSpec(
                name="Ошибки шаблона",
                headers=err_headers,
                rows=err_rows,
            )
        )

    return sheets


def write_consolidation_output(
    excel_writer: Any,
    consolidated_data: List[Dict[str, Any]],
    output_path: Path,
    target_date: str,
    curator: Optional[str],
    curator_config: Optional[Dict[str, Any]],
    template_errors: List[Dict[str, Any]],
) -> tuple[bool, Optional[Path], Optional[str]]:
    """Persist consolidated report using modern or legacy writer interfaces."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if excel_writer is not None and hasattr(excel_writer, "write_workbook"):
        sheets = build_consolidation_sheets(consolidated_data, target_date, curator, template_errors)
        res = excel_writer.write_workbook(
            target_path=output_path,
            sheets=sheets,
            options=ExportOptions(create_backup=True, atomic_replace=True),
        )
        if not res.success:
            return False, None, res.warning or "Ошибка записи файла Excel"
        return True, res.output_path, None

    if excel_writer is not None and hasattr(excel_writer, "write_report"):
        write_kwargs: Dict[str, Any] = {}
        if template_errors:
            write_kwargs["template_errors"] = template_errors
        if curator_config:
            write_kwargs["curator"] = curator
            write_kwargs["curator_config"] = curator_config
        write_ok = bool(excel_writer.write_report(consolidated_data, output_path, **write_kwargs))
        if not write_ok:
            return False, None, "Ошибка записи файла Excel"
        return True, output_path, None

    writer = ExcelReportWriter()
    sheets = build_consolidation_sheets(consolidated_data, target_date, curator, template_errors)
    res = writer.write_workbook(
        target_path=output_path,
        sheets=sheets,
        options=ExportOptions(create_backup=True, atomic_replace=True),
    )
    if not res.success:
        return False, None, res.warning or "Ошибка записи файла Excel"
    return True, res.output_path, None
