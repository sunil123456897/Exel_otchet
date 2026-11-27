import os
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from openpyxl.workbook.workbook import Workbook

from core.domain.normalization import parse_decimal
from core.infra.excel_safety import excel_safe_text

logger = logging.getLogger(__name__)


def _safe_text(value: Any) -> Any:
    return excel_safe_text(value)


DEFAULT_HEADERS = [
    "Источник",
    "ЗАКАЗЧИК",
    "ИСПОЛНИТЕЛЬ",
    "Приход",
    "Расход",
    "Комиссия",
    "ИТОГ",
    "% посредника",
    "посредник 1(кэш)",
    "посредник 2",
    "Фильтры",
]

BORIS_HEADERS = [
    "Источник",
    "ЗАКАЗЧИК",
    "ИСПОЛНИТЕЛЬ",
    "Приход",
    "Расход",
    "Комиссия",
    "ИТОГ",
    "% посредника",
    "посредник 1(кэш)",
    "% посредник 2",
    "посредник 2",
    "Фильтры",
]

IVAN_HEADERS = [
    "Сотрудник",
    "ЗАКАЗЧИК",
    "ИСПОЛНИТЕЛЬ",
    "Приход",
    "Расход",
    "Комиссия",
    "ИТОГ",
    "ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ",
    "% посредника",
    "посредник 1(кэш)",
    "посредник 2",
    "Курс",
    "Сумма",
    "Валюта",
    "Фильтры",
]

_CURATOR_HEADERS = {
    "boris": BORIS_HEADERS,
    "ivan": IVAN_HEADERS,
}


def safe_decimal(v: Any, default: Decimal = Decimal("0")) -> Decimal:
    """Coerce a financial cell value to Decimal without float loss."""
    if v is None or v == "":
        return Decimal(default)
    if isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        return Decimal("1") if v else Decimal("0")
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    try:
        return parse_decimal(v, quantize_cents=False, default_zero=False)
    except Exception:
        return Decimal(default)


def get_row_values(r: Dict[str, Any], curator: Optional[str] = None) -> List[Any]:
    if curator == "boris":
        return [
            _safe_text(v)
            for v in [
                r.get("Источник", ""),
                r.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)", ""),
                r.get("ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)", ""),
                safe_decimal(r.get("сумма платежа ПРИХОД", 0)),
                safe_decimal(r.get("сумма платежа РАСХОД", 0)),
                safe_decimal(r.get("комиссия", 0)),
                safe_decimal(r.get("ИТОГ", 0)),
                safe_decimal(r.get("% посредника", 0)),
                safe_decimal(r.get("посредник 1(кэш)", 0)),
                safe_decimal(r.get("% посредник 2", 0)),
                safe_decimal(r.get("посредник 2", 0)),
                r.get("фильтры", ""),
            ]
        ]
    elif curator == "ivan":
        return [
            _safe_text(v)
            for v in [
                r.get("Сотрудник", r.get("Источник", "")),
                r.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)", ""),
                r.get("ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)", ""),
                safe_decimal(r.get("сумма платежа ПРИХОД", 0)),
                safe_decimal(r.get("сумма платежа РАСХОД", 0)),
                safe_decimal(r.get("комиссия", 0)),
                safe_decimal(r.get("ИТОГ", 0)),
                safe_decimal(r.get("ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ", 0)),
                safe_decimal(r.get("% посредника", 0)),
                safe_decimal(r.get("посредник 1(кэш)", 0)),
                safe_decimal(r.get("посредник 2", 0)),
                safe_decimal(r.get("курс", 0)),
                safe_decimal(r.get("сумма", 0)),
                r.get("валюта", ""),
                r.get("фильтры", ""),
            ]
        ]
    else:
        return [
            _safe_text(v)
            for v in [
                r.get("Источник", ""),
                r.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)", ""),
                r.get("ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)", ""),
                safe_decimal(r.get("сумма платежа ПРИХОД", 0)),
                safe_decimal(r.get("сумма платежа РАСХОД", 0)),
                safe_decimal(r.get("комиссия", 0)),
                safe_decimal(r.get("ИТОГ", 0)),
                safe_decimal(r.get("% посредника", 0)),
                safe_decimal(r.get("посредник 1(кэш)", 0)),
                safe_decimal(r.get("посредник 2", 0)),
                r.get("фильтры", ""),
            ]
        ]


def sheet_sort_key(n: str) -> tuple[int, int, int, int]:
    special_order = ["ВСЕ ОПЕРАЦИИ", "ДАШБОРД", "АНАЛИТИКА", "СВОД"]
    if "." in n:
        try:
            p = n.split(".")
            if len(p) == 3:
                return (0, int(p[2]), int(p[1]), int(p[0]))
            return (0, 9999, int(p[1]), int(p[0]))
        except (ValueError, IndexError):
            return (0, 9999, 99, 99)
    return (1, 0, 0, special_order.index(n) if n in special_order else 99)


def reorder_workbook_sheets(wb: Workbook) -> None:
    if not wb.sheetnames:
        wb.create_sheet("СВОД")
    for i, n in enumerate(sorted(wb.sheetnames, key=sheet_sort_key)):
        curr = wb.sheetnames.index(n)
        offset = i - curr
        if offset != 0:
            wb.move_sheet(n, offset=offset)


def atomic_replace_file(tmp: str, path_abs: str, default_path: str) -> bool:
    try:
        if os.path.exists(path_abs):
            try:
                os.replace(tmp, path_abs)
            except PermissionError:
                logger.error(
                    "Файл занят: Закройте '%s' в Excel! Временный файл сохранён: %s",
                    default_path,
                    tmp,
                )
                return False
        else:
            os.rename(tmp, path_abs)
        return True
    except Exception as e:
        logger.error(f"Save failed: {e}")
        return False


def parse_and_validate_row_date(
    r: Dict[str, Any], today: Any, report_path: str
) -> Optional[tuple[str, datetime]]:
    d = r.get("Дата")
    if not d:
        logger.warning(
            "TEMPORAL FILTER: Row from %s has no date and will be skipped.", r.get("Источник")
        )
        return None

    if hasattr(d, "strftime") and hasattr(d, "date"):
        d_str = d.strftime("%d.%m.%Y")
        dt = d
    else:
        try:
            dt = datetime.strptime(str(d), "%d.%m.%Y")
            d_str = dt.strftime("%d.%m.%Y")
        except ValueError:
            try:
                dt = datetime.strptime(str(d)[:10], "%Y-%m-%d")
                d_str = dt.strftime("%d.%m.%Y")
            except ValueError:
                logger.warning(
                    "TEMPORAL FILTER: Row from %s has invalid date '%s' and will be skipped.",
                    r.get("Источник"),
                    d,
                )
                return None

    if dt.date() > today:
        logger.warning(
            "TEMPORAL FILTER: Future date %s from %s will be skipped.", d, r.get("Источник")
        )
        try:
            from core.domain.data_loss_log import record_loss

            record_loss(
                source=report_path,
                kind="future_date",
                reason=f"date {d} is in the future",
                field="Дата",
                original_value=d,
            )
        except Exception:
            logger.debug("record_loss failed for future date %s", d, exc_info=True)
        return None

    return d_str, dt


def group_rows_by_valid_date(
    data: List[Dict[str, Any]], report_path: str
) -> dict[str, List[Dict[str, Any]]]:
    today = datetime.now().date()
    dbd: dict[str, List[Dict[str, Any]]] = {}
    for r in data:
        if r is None:
            logger.warning("TEMPORAL FILTER: None row encountered and will be skipped.")
            continue
        parsed = parse_and_validate_row_date(r, today, report_path)
        if parsed is not None:
            d_str, _ = parsed
            dbd.setdefault(d_str, []).append(r)
    return dbd
