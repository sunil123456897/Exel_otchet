"""Извлечение и фильтрация дат из имён листов Excel."""

from __future__ import annotations

import logging
import re
from datetime import datetime, date
from typing import Any, Optional

logger = logging.getLogger(__name__)


def extract_date_from_sheet(sheet_name: str, **kwargs: Any) -> Any:
    """Извлечь дату из имени листа.

    Поддерживаемые форматы: DD.MM.YYYY, DD.MM.YY, DD,MM,YY и т.д.
    Если год не указан — лист считается некорректным и игнорируется.

    Если передан ``with_year_hint=True``, возвращает словарь
    ``{"date": "DD.MM.YYYY", "year_hint": <int>}`` — год выносится наружу,
    чтобы вызывающий код мог использовать его как fallback для строк без
    явной даты (см. ``CalamineReader._unpack_sheet_date_meta``).
    """
    if not sheet_name:
        return None
    # Очистка невидимых и непечатаемых Unicode символов
    clean_name = "".join(c for c in str(sheet_name) if c.isprintable()).strip()
    clean_name = clean_name.replace("\u200b", "").replace("\ufeff", "")

    pat = re.compile(r"(^|[^0-9])(\d{1,2})[.,](\d{1,2})(?:[.,](\d{2}|\d{4}))?([^0-9]|$)")
    m = pat.search(clean_name)
    if m:
        try:
            d, month = int(m.group(2)), int(m.group(3))
            year_token = m.group(4)
            # Бизнес-правило: лист без явного года (напр. "13.04") невалиден.
            # Реальная фильтрация дублируется в file_processor._has_explicit_year.
            if year_token is None:
                return None
            y = int(year_token)
            if len(year_token) == 2:
                # Y2K pivot (Excel default): 00-29 → 20XX, 30-99 → 19XX.
                # Without this, "01.01.99" became 2099 (future) and the
                # whole sheet's rows were silently dropped by the date filter.
                y += 2000 if y < 30 else 1900
            normalized = datetime(y, month, d).strftime("%d.%m.%Y")
            if kwargs.get("with_year_hint"):
                return {
                    "date": normalized,
                    "year_hint": y,
                }
            return normalized
        except Exception:
            logger.warning(
                "INVALID DATE in sheet '%s'. Date will be skipped.",
                sheet_name,
                exc_info=True,
            )
            return None
    return None


def parse_scope_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d.%m.%Y").date()
    except ValueError:
        return None


def sheet_date_matches_scope(
    sheet_date: str,
    target_date_str: Optional[str] = None,
    start_date_str: Optional[str] = None,
    end_date_str: Optional[str] = None,
) -> bool:
    target = parse_scope_date(target_date_str)
    start = parse_scope_date(start_date_str)
    end = parse_scope_date(end_date_str)
    if target is None and (start is None or end is None):
        return True

    if len(sheet_date) != 10:
        return False
    try:
        sheet_dt = datetime.strptime(sheet_date, "%d.%m.%Y").date()
    except ValueError:
        return False
    if target is not None:
        return sheet_dt == target
    # The guard above (`target is None and (start is None or end is
    # None) -> return True`) guarantees that here, with target None, BOTH
    # start and end are non-None. Assert it so the comparison is provably
    # safe (and mypy can narrow the Optional[date]).
    assert start is not None and end is not None
    return start <= sheet_dt <= end
