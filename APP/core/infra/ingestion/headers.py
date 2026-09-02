"""HeaderDetectionMixin — поиск, скоринг и классификация строк заголовков.

Методы читают конфигурацию рантайм-инстанса CalamineReader
(markers/aliases/_normalized_*/_strict_template_enabled), поэтому оформлены
миксином: итоговый объект собирается в CalamineReader.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Callable, Dict, List, Optional

from core.infra.ingestion.constants import (
    MAX_HEADER_SCAN_ROWS,
    STRICT_HELPER_HEADERS,
    STRICT_OPTIONAL_KEYS,
    STRICT_SOFT_MISSING_KEYS,
    STRICT_TEMPLATE_ORDER,
)

logger = logging.getLogger(__name__)


def normalize_header_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).lower()
    text = text.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    text = "".join(ch for ch in text if ch.isprintable())
    text = re.sub(r"\s+", " ", text).strip()
    return text.rstrip(": ")


class HeaderDetectionMixin:
    """Кластер логики заголовков: нормализация, маппинг колонок, шаблон.

    Атрибуты ниже предоставляет рантайм-инстанс CalamineReader
    (декларации нужны только статической проверке).
    """

    markers: Dict[str, Any]
    aliases: Dict[str, List[str]]
    _strict_template_enabled: bool
    _normalized_markers: Dict[str, List[str]]
    _normalized_aliases: Dict[str, List[str]]
    _row_has_values: Callable[[List[Any]], bool]

    def _preferred_header_name(self, key: str) -> str:
        values = self.markers.get(key, [])
        if isinstance(values, list):
            return str(values[0]) if values else key
        return str(values)

    def _matches_any_header_token(self, header_value: str, tokens: List[str]) -> bool:
        return any(token and token in header_value for token in tokens)

    def _build_mapped_by_index(self, col_map: Dict[str, int], header_count: int) -> Dict[int, str]:
        mapped: Dict[int, str] = {}
        for key in STRICT_TEMPLATE_ORDER:
            col_idx = col_map.get(key)
            if col_idx is not None and col_idx < header_count and col_idx not in mapped:
                mapped[col_idx] = key
        return mapped

    def _find_hard_structure_error(
        self, header_row: List[Any], normalized_headers: List[str], mapped_by_index: Dict[int, str]
    ) -> Optional[tuple[str, str]]:
        missing_keys = [k for k in STRICT_TEMPLATE_ORDER if k not in mapped_by_index.values()]
        hard_missing = [k for k in missing_keys if k not in STRICT_OPTIONAL_KEYS]
        if hard_missing:
            return (
                "hard_structure",
                "missing columns: "
                + ", ".join(self._preferred_header_name(k) for k in hard_missing),
            )

        real_unexpected = [
            str(header_row[idx]).strip()
            for idx, val in enumerate(normalized_headers)
            if val
            and idx not in mapped_by_index
            and not self._is_soft_extra_header(idx, str(header_row[idx]).strip(), mapped_by_index)
        ]
        if real_unexpected:
            return ("hard_structure", f"unexpected columns: {', '.join(real_unexpected)}")

        present_keys = [k for _, k in sorted(mapped_by_index.items())]
        expected_order = [k for k in STRICT_TEMPLATE_ORDER if k in present_keys]
        if present_keys != expected_order:
            return ("hard_structure", "column order mismatch: " + " -> ".join(present_keys))
        return None

    def _find_alias_only_headers(
        self, header_row: List[Any], normalized_headers: List[str], mapped_by_index: Dict[int, str]
    ) -> List[str]:
        alias_only: List[str] = []
        for idx, key in sorted(mapped_by_index.items()):
            h_val = normalized_headers[idx]
            if self._matches_any_header_token(h_val, self._normalized_markers.get(key, [])):
                continue
            alias_match = next(
                (a for a in self._normalized_aliases.get(key, []) if a and a in h_val),
                None,
            )
            if alias_match is None and key == "broker1" and h_val == "посредник":
                alias_match = h_val
            if alias_match:
                alias_only.append(
                    f"{str(header_row[idx]).strip()} -> {self._preferred_header_name(key)}"
                )
        return alias_only

    def _classify_header_structure(
        self, header_row: List[Any], col_map: Dict[str, int]
    ) -> tuple[Optional[str], Optional[str]]:
        if not self._strict_template_enabled:
            return None, None

        normalized_headers = [normalize_header_text(v) for v in header_row]
        mapped_by_index = self._build_mapped_by_index(col_map, len(normalized_headers))
        if not mapped_by_index:
            return None, None

        hard_err = self._find_hard_structure_error(header_row, normalized_headers, mapped_by_index)
        if hard_err:
            return hard_err

        alias_only_headers = self._find_alias_only_headers(
            header_row, normalized_headers, mapped_by_index
        )
        if alias_only_headers:
            return ("soft_structure", "unsupported header name: " + "; ".join(alias_only_headers))

        soft_reasons = []
        missing_keys = [k for k in STRICT_TEMPLATE_ORDER if k not in mapped_by_index.values()]
        unexpected_header_items = [
            (idx, str(header_row[idx]).strip())
            for idx, value in enumerate(normalized_headers)
            if value and idx not in mapped_by_index
        ]
        helper_headers = [
            header
            for idx, header in unexpected_header_items
            if self._is_soft_extra_header(idx, header, mapped_by_index)
        ]
        if helper_headers:
            soft_reasons.append("helper columns: " + ", ".join(helper_headers))
        soft_missing = [
            self._preferred_header_name(key)
            for key in missing_keys
            if key in STRICT_SOFT_MISSING_KEYS
        ]
        if soft_missing:
            soft_reasons.append("missing optional columns: " + ", ".join(soft_missing))
        if soft_reasons:
            return ("soft_structure", "; ".join(soft_reasons))

        return None, None

    @staticmethod
    def _should_skip_commission_match(key: str, value: str) -> bool:
        return key == "commission" and "посредник" in value

    @staticmethod
    def _should_skip_currency_amount_match(key: str, value: str) -> bool:
        return key == "currency_amount" and "сумма платеж" in value

    @staticmethod
    def _is_boris_second_percent_header(
        idx: int,
        normalized_header: str,
        mapped_by_index: Dict[int, str],
    ) -> bool:
        if normalized_header != "%":
            return False

        positions = {key: col_idx for col_idx, key in mapped_by_index.items()}
        percent_idx = positions.get("percent_broker")
        broker1_idx = positions.get("broker1")
        broker2_idx = positions.get("broker2")
        if percent_idx is None or broker1_idx is None or broker2_idx is None:
            return False

        return percent_idx < broker1_idx < idx < broker2_idx

    def _is_soft_extra_header(
        self,
        idx: int,
        header: str,
        mapped_by_index: Dict[int, str],
    ) -> bool:
        normalized_header = normalize_header_text(header)
        return normalized_header in STRICT_HELPER_HEADERS or self._is_boris_second_percent_header(
            idx,
            normalized_header,
            mapped_by_index,
        )

    def _find_header_index(
        self,
        header_values: List[str],
        tokens: List[str],
        key: str,
        *,
        exact: bool,
    ) -> Optional[int]:
        for idx, value in enumerate(header_values):
            if self._should_skip_commission_match(key, value):
                continue
            if self._should_skip_currency_amount_match(key, value):
                continue
            if exact and value in tokens:
                return idx
            if not exact and any(token in value for token in tokens):
                return idx
        return None

    def _find_alias_index(
        self,
        header_values: List[str],
        alias_lowers: List[str],
        key: str,
    ) -> Optional[int]:
        found_idx = self._find_header_index(header_values, alias_lowers, key, exact=True)
        if found_idx is not None:
            return found_idx

        for alias in alias_lowers:
            for idx, value in enumerate(header_values):
                if self._should_skip_commission_match(key, value):
                    continue
                if self._should_skip_currency_amount_match(key, value):
                    continue
                if alias in value or (
                    key == "broker1" and value == "посредник" and "посредник 2" not in value
                ):
                    return idx
        return None

    def _map_columns(self, header_row: List[Any]) -> tuple[Dict[str, int], bool]:
        """Сопоставить колонки заголовка с известными маркерами.

        Returns:
            (col_map, used_aliases) — словарь маппинга и флаг использования алиасов.
        """
        col_map = {}
        used_aliases = False
        header_values = [normalize_header_text(val) for val in header_row]

        for key in self.markers:
            marker_lowers = self._normalized_markers.get(key, [])
            found_idx = self._find_header_index(header_values, marker_lowers, key, exact=True)
            if found_idx is None:
                found_idx = self._find_header_index(header_values, marker_lowers, key, exact=False)

            if found_idx is None and key in self.aliases:
                alias_lowers = self._normalized_aliases.get(key, [])
                found_idx = self._find_alias_index(header_values, alias_lowers, key)
                if found_idx is not None:
                    used_aliases = True

            if found_idx is not None:
                col_map[key] = found_idx

        second_percent_idx = self._find_boris_second_percent_index(header_values, col_map)
        if second_percent_idx is not None:
            col_map["percent_broker2"] = second_percent_idx

        return col_map, used_aliases

    @classmethod
    def _find_boris_second_percent_index(
        cls,
        header_values: List[str],
        col_map: Dict[str, int],
    ) -> Optional[int]:
        mapped_by_index = {col_idx: key for key, col_idx in col_map.items()}
        for idx, value in enumerate(header_values):
            if cls._is_boris_second_percent_header(idx, value, mapped_by_index):
                return idx
        return None

    @staticmethod
    def _header_match_score(row_str: str, header_search_terms: List[tuple[str, ...]]) -> int:
        return sum(1 for terms in header_search_terms if any(alias in row_str for alias in terms))

    @staticmethod
    def _is_valid_header_map(map_res: Dict[str, int]) -> bool:
        return "amount" in map_res and ("customer" in map_res or "contractor" in map_res)

    def _find_best_header_candidate(
        self,
        rows_sample: List[Any],
        header_search_terms: List[tuple[str, ...]],
    ) -> tuple[
        Optional[int], Optional[Dict[str, int]], Optional[str], Optional[str], set[str], int
    ]:
        max_score = 0
        standard_keys = set()
        best_header_idx = None
        best_col_map = None
        best_structure_kind = None
        best_structure_reason = None

        for idx, row in enumerate(rows_sample[:MAX_HEADER_SCAN_ROWS]):
            if not self._row_has_values(row):
                continue

            row_str = " ".join(normalize_header_text(v) for v in row if v is not None)
            score = self._header_match_score(row_str, header_search_terms)
            if score < 2 or score <= max_score:
                continue

            map_res, _ = self._map_columns(row)
            if not self._is_valid_header_map(map_res):
                continue

            structure_kind, structure_reason = self._classify_header_structure(row, map_res)
            max_score = score
            standard_keys = set(map_res.keys())
            best_header_idx = idx
            best_col_map = map_res
            best_structure_kind = structure_kind
            best_structure_reason = structure_reason

            if score >= 5 or len(standard_keys) >= 5:
                break

        return (
            best_header_idx,
            best_col_map,
            best_structure_kind,
            best_structure_reason,
            standard_keys,
            max_score,
        )
