"""Data row validation logic for financial ingestion."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from core.domain.data_schemas import FinancialRowSchema
from core.domain.interfaces import IValidator

logger = logging.getLogger(__name__)

_DEFAULT_JUNK_TOTALS = frozenset({"итого", "всего", "итог", "итог дня", "итоги дня"})
_DEFAULT_JUNK_MARKERS = ("заказчик", "исполнитель", "приход", "расход")
_DEFAULT_HEADER_WORDS = (
    "% посредника",
    "заказчик",
    "исполнитель",
    "сумма платежа",
    "комиссия",
    "итог",
    "итого",
    "всего",
    "фильтры",
    "посредник",
    "приход",
    "расход",
)


class Validator(IValidator):
    """Валидатор строк данных — отбрасывает мусор и заголовки."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        v_cfg = config.get("validation", {})
        self._junk_totals = frozenset(v_cfg.get("junk_totals", _DEFAULT_JUNK_TOTALS))
        self._junk_markers = tuple(v_cfg.get("junk_markers", _DEFAULT_JUNK_MARKERS))
        self._header_words = v_cfg.get("header_words", _DEFAULT_HEADER_WORDS)

    @staticmethod
    def _is_header_like(s_norm: str, header_words: tuple[str, ...]) -> bool:
        """Check if a normalised string is a leaked column header.

        Uses word-boundary matching so company names like 'Приходько'
        don't match the header word 'приход'. Values containing digits
        (e.g. '100.00 (комиссия)') are treated as data, not headers.
        """
        if any(c.isdigit() for c in s_norm):
            return False
        for w in header_words:
            if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", s_norm):
                return True
        return False

    @staticmethod
    def _is_empty_or_zero(customer: str, contractor: str, filters: str, amount_val: Any) -> bool:
        if customer or contractor or filters:
            return False
        if amount_val is None:
            return True
        return str(amount_val).strip() in {"", "0", "0.00", "0.0", "0,00", "0,0"}

    def _has_header_words_in_fields(self, row: Dict[str, Any]) -> bool:
        for key, val in row.items():
            if (isinstance(key, str) and key.startswith("_")) or val is None:
                continue
            s_norm = " ".join(str(val).lower().split())
            if self._is_header_like(s_norm, self._header_words):
                return True
        for key in ["amount", "income", "expense", "commission", "total"]:
            v = row.get(key)
            if v is not None:
                v_str = " ".join(str(v).lower().split())
                if self._is_header_like(v_str, self._header_words):
                    return True
        return False

    def _has_excessive_junk(self, row: Dict[str, Any]) -> bool:
        name_keys = {"customer", "contractor"}
        hits = 0
        for k, v in row.items():
            if v is None or k in name_keys or (isinstance(k, str) and k.startswith("_")):
                continue
            v_str = " ".join(str(v).lower().split())
            if any(m in v_str for m in self._junk_totals):
                hits += 1
                if hits >= 2:
                    return True
        return False

    def _has_junk_marker_cluster(self, row: Dict[str, Any]) -> bool:
        filled_names = sum(
            1 for k in ["customer", "contractor"] if row.get(k) and str(row.get(k)).strip()
        )
        if filled_names < 2:
            return False
        row_str = " ".join(
            " ".join(str(v).lower().split())
            for k, v in row.items()
            if v is not None and not (isinstance(k, str) and k.startswith("_"))
        )
        return sum(1 for m in self._junk_markers if m in row_str) >= 3

    def validate_row(self, row: Dict[str, Any]) -> bool:
        """Return True if row contains valid financial data, False if junk/header."""
        customer = str(row.get("customer", "")).strip()
        contractor = str(row.get("contractor", "")).strip()
        filters = str(row.get("filters", "")).strip()

        if self._is_empty_or_zero(customer, contractor, filters, row.get("amount")):
            return False
        if self._has_header_words_in_fields(row) or self._has_excessive_junk(row):
            return False
        if self._has_junk_marker_cluster(row):
            return False

        try:
            from pydantic import ValidationError

            FinancialRowSchema(**row)
            return True
        except ValidationError as e:
            logger.warning("Pydantic validation failed for data row: %s | Row: %s", e, row)
            return False

    def get_errors(self) -> List[str]:
        """Вернуть список ошибок валидации (пусто — заглушка)."""
        return []
