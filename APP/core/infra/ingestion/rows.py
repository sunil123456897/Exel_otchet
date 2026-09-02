"""RowProcessingMixin — валидация, коэрция и сборка строк данных.

Методы читают конфигурацию рантайм-инстанса CalamineReader
(_normalized_markers/_aliases, _current_file_path) и вызывают
_record_data_loss, поэтому оформлены миксином.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional

from core.domain.utils_helpers import to_decimal, to_decimal_percent
from core.infra.ingestion.constants import NUMERIC_FIELDS
from core.infra.ingestion.headers import normalize_header_text

logger = logging.getLogger(__name__)


class RowProcessingMixin:
    """Кластер построчной обработки: мусор-фильтр, коэрция, payload.

    Атрибуты ниже предоставляет рантайм-инстанс CalamineReader
    (декларации нужны только статической проверке).
    """

    _normalized_markers: Dict[str, List[str]]
    _normalized_aliases: Dict[str, List[str]]
    _record_data_loss: Callable[..., None]

    @staticmethod
    def _row_has_values(row: List[Any]) -> bool:
        return any(v is not None and v != "" for v in row)

    @staticmethod
    def _is_trash_row(row: List[Any]) -> bool:
        for v in row:
            if v is None or isinstance(v, (int, float, Decimal, bool)):
                continue
            text = normalize_header_text(v)
            if not text:
                continue
            if text in {
                "итого",
                "всего",
                "итог",
                "итог дня",
                "итоги дня",
                "название клиента",
                "процентном формате",
                "в процентном формате",
            }:
                return True
            if text.startswith(("итог дня", "итоги дня", "итого по", "всего по")):
                return True
        return False

    def _coerce_numeric_cell(self, key: str, val: Any) -> tuple[Any, bool, bool]:
        if isinstance(val, bool):
            return Decimal("0.00"), False, False
        if isinstance(val, (int, float)):
            if isinstance(val, float) and (val != val or val in (float("inf"), float("-inf"))):
                return Decimal("0.00"), False, True
            d_val = Decimal(str(val))
            return d_val, d_val != 0, False

        try:
            d_val = (
                to_decimal_percent(val)
                if key in {"percent_broker", "percent_broker2"}
                else to_decimal(val)
            )
            return d_val, d_val != 0, False
        except Exception:
            logger.debug(
                "Decimal conversion failed for key=%s val=%s, falling back to text match",
                key,
                repr(val),
                exc_info=True,
            )
            normalized_value = normalize_header_text(val)
            header_terms = {
                term
                for term in (
                    self._normalized_markers.get(key, []) + self._normalized_aliases.get(key, [])
                )
                if term
            }
            if normalized_value in header_terms:
                return val, False, False
            self._record_data_loss(
                source=getattr(self, "_current_file_path", "") or "",
                kind="numeric_coercion",
                reason=f"could not parse {key!r} value as number",
                field=key,
                original_value=val,
            )
            if key == "amount":
                return val, False, True
            return None, False, True

    @staticmethod
    def _apply_shifted_columns_fix(
        raw_data: Dict[str, Any],
        row: List[Any],
        row_len: int,
        amount_idx: Optional[int],
        commission_idx: Optional[int],
        total_idx: Optional[int],
        row_has_numeric_text_warning: bool,
        row_warning_reason: Optional[str],
    ) -> tuple[Dict[str, Any], bool, Optional[str]]:
        amount_val = raw_data.get("amount")
        commission_val = raw_data.get("commission")
        total_val = raw_data.get("total")
        next_total_val = (
            row[total_idx + 1] if total_idx is not None and total_idx + 1 < row_len else None
        )

        if (
            isinstance(amount_val, str)
            and commission_idx is not None
            and total_idx is not None
            and amount_idx is not None
            and commission_idx == amount_idx + 1
            and total_idx == commission_idx + 1
            and isinstance(commission_val, Decimal)
            and isinstance(total_val, Decimal)
            and abs(total_val) <= Decimal("1")
            and isinstance(next_total_val, (int, float))
        ):
            raw_data["amount"] = commission_val
            raw_data["commission"] = total_val
            raw_data["total"] = Decimal(str(next_total_val))
            row_has_numeric_text_warning = True
            row_warning_reason = "shifted columns after amount"

        return raw_data, row_has_numeric_text_warning, row_warning_reason

    @staticmethod
    def _attach_warning_metadata(
        raw_data: Dict[str, Any],
        row_has_numeric_text_warning: bool,
        row_warning_reason: Optional[str],
        current_is_warning: bool,
        current_warning_kind: Optional[str],
        current_warning_reason: Optional[str],
    ) -> None:
        if row_has_numeric_text_warning:
            raw_data["is_template_warning"] = True
            raw_data["_template_warning_kind"] = "template_warning"
            raw_data["_template_warning_reason"] = (
                row_warning_reason or "numeric text in numeric field"
            )
            return

        raw_data["is_template_warning"] = current_is_warning
        if current_warning_kind:
            raw_data["_template_warning_kind"] = current_warning_kind
            raw_data["_template_warning_reason"] = current_warning_reason

    def _populate_cell_values(
        self,
        row: List[Any],
        active_col_items: tuple[tuple[str, int], ...],
    ) -> tuple[Dict[str, Any], bool, bool, bool, Optional[str]]:
        row_data: Dict[str, Any] = {}
        has_data = False
        has_financial = False
        has_warning = False
        warning_reason: Optional[str] = None
        row_len = len(row)

        for key, col_idx in active_col_items:
            if col_idx >= row_len:
                continue
            val = row[col_idx]
            if val is None or val == "":
                continue

            has_data = True
            if key in NUMERIC_FIELDS:
                parsed_val, has_fin, num_warning = self._coerce_numeric_cell(key, val)
                row_data[key] = parsed_val
                if has_fin:
                    has_financial = True
                if num_warning:
                    has_warning = True
                    if warning_reason is None:
                        warning_reason = f"text in numeric field: {key}"
            else:
                row_data[key] = val

        return row_data, has_data, has_financial, has_warning, warning_reason

    def _is_section_header_row(
        self,
        row: List[Any],
        i: int,
        sheet_name: str,
        active_col_items: tuple[tuple[str, int], ...],
    ) -> bool:
        unique_texts = {
            str(val).strip().strip("\"'").strip().lower()
            for val in row
            if val is not None and val != "" and str(val).strip().strip("\"'").strip()
        }
        if len(unique_texts) <= 1:
            logger.debug(
                f"Row {i + 1} in {sheet_name} looks like a section header (text in numeric column, no real numbers)"
            )
            return True

        customer_idx = next((ci for key, ci in active_col_items if key == "customer"), None)
        if customer_idx is not None and customer_idx < len(row):
            cust_text = str(row[customer_idx]).strip() if row[customer_idx] is not None else ""
            if cust_text.startswith('"') and len(cust_text) < 30:
                logger.debug(
                    f"Row {i + 1} in {sheet_name} looks like a section header (quoted customer '{cust_text}', no financial data)"
                )
                return True
        return False

    def _build_data_row_payload(
        self,
        row: List[Any],
        i: int,
        sheet_name: str,
        f_path_abs: str,
        sheet_date: str,
        sheet_year_hint: Optional[int],
        active_col_items: tuple[tuple[str, int], ...],
        amount_idx: Optional[int],
        commission_idx: Optional[int],
        total_idx: Optional[int],
        current_is_warning: bool,
        current_warning_kind: Optional[str],
        current_warning_reason: Optional[str],
        file_basename: str,
    ) -> Optional[Dict[str, Any]]:
        raw_data = {
            "_sheet_name": sheet_name,
            "_row_index": i + 1,
            "_file_path": f_path_abs,
            "date": sheet_date,
            "_sheet_year_hint": sheet_year_hint,
        }

        cell_data, has_data, has_financial, row_has_numeric_text_warning, row_warning_reason = (
            self._populate_cell_values(row, active_col_items)
        )
        raw_data.update(cell_data)

        raw_data, row_has_numeric_text_warning, row_warning_reason = (
            self._apply_shifted_columns_fix(
                raw_data,
                row,
                len(row),
                amount_idx,
                commission_idx,
                total_idx,
                row_has_numeric_text_warning,
                row_warning_reason,
            )
        )

        if not (has_data and (has_financial or row_has_numeric_text_warning)):
            if has_data:
                logger.debug(f"Row {i + 1} in {sheet_name} has data but no financial values")
            return None

        if row_has_numeric_text_warning and not has_financial:
            if self._is_section_header_row(row, i, sheet_name, active_col_items):
                return None

        self._attach_warning_metadata(
            raw_data,
            row_has_numeric_text_warning,
            row_warning_reason,
            current_is_warning,
            current_warning_kind,
            current_warning_reason,
        )
        raw_data["_source_info"] = f"{file_basename} | {sheet_name} | Row {i + 1}"
        return raw_data
