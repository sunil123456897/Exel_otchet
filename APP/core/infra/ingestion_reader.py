"""Ingestion Core — движок чтения Excel файлов.

Фасад декомпозированного движка:
- CalamineReader — оркестрация чтения (двухпроходный алгоритм);
  логика заголовков и строк живёт в миксинах пакета ``core.infra.ingestion``
- extract_date_from_sheet — извлечение даты из имени листа

Публичный API модуля не менялся: CalamineReader, extract_date_from_sheet,
_normalize_header_text.
"""

from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from python_calamine import CalamineWorkbook

from core.infra.utils import get_local_copy
from core.infra.ingestion.constants import (
    MAX_HEADER_SCAN_ROWS,
    STRICT_OPTIONAL_KEYS,
    STRICT_TEMPLATE_ORDER,
)
from core.infra.ingestion.dates import (
    extract_date_from_sheet,
    sheet_date_matches_scope,
)
from core.infra.ingestion.headers import HeaderDetectionMixin, normalize_header_text
from core.infra.ingestion.rows import RowProcessingMixin

logger = logging.getLogger(__name__)

# Обратная совместимость: тесты импортируют приватное имя из этого модуля.
_normalize_header_text = normalize_header_text


class CalamineReader(HeaderDetectionMixin, RowProcessingMixin):
    """Чтение Excel файлов через python-calamine с маппингом колонок.

    Оптимизации:
    - Локальная копия для сетевых дисков
    - Двухпроходный алгоритм (поиск заголовков → чтение данных)
    - Пропуск Pydantic model_dump для производительности
    """

    def __init__(
        self,
        markers: Dict[str, Any],
        aliases: Dict[str, List[str]],
        drive_letters: tuple[str, ...] = ("Q", "Z"),
    ) -> None:
        self.markers = markers
        self.aliases = aliases
        self.drive_letters = tuple(d.upper() for d in drive_letters)
        required_strict_keys = set(STRICT_TEMPLATE_ORDER) - STRICT_OPTIONAL_KEYS
        self._strict_template_enabled = required_strict_keys.issubset(set(markers))
        self._normalized_markers = {
            key: [normalize_header_text(v) for v in (val if isinstance(val, list) else [val])]
            for key, val in markers.items()
        }
        self._normalized_aliases = {
            key: [normalize_header_text(v) for v in values] for key, values in aliases.items()
        }
        self._header_search_terms = []
        for key in self.markers:
            terms = []
            terms.extend(self._normalized_markers.get(key, []))
            terms.extend(self._normalized_aliases.get(key, []))
            seen = set()
            uniq = []
            for term in terms:
                if term and term not in seen:
                    seen.add(term)
                    uniq.append(term)
            self._header_search_terms.append(tuple(uniq))

    @staticmethod
    def _record_data_loss(
        source: str,
        kind: str,
        reason: str,
        row_index: Optional[int] = None,
        sheet: Optional[str] = None,
        field: Optional[str] = None,
        original_value: Any = None,
    ) -> None:
        from core.domain.data_loss_log import record_loss

        try:
            record_loss(
                source=source,
                kind=kind,
                reason=reason,
                row_index=row_index,
                sheet=sheet,
                field=field,
                original_value=original_value,
            )
        except Exception:
            logger.warning(
                "Failed to record data loss for source=%s kind=%s reason=%s",
                source,
                kind,
                reason,
                exc_info=True,
            )

    @staticmethod
    def _should_skip_sheet(sheet_name: str) -> bool:
        return sheet_name.startswith("_") or sheet_name in ("АНАЛИТИКА", "СВОД")

    @staticmethod
    def _unpack_sheet_date_meta(sheet_name: str) -> tuple[Optional[str], Optional[int]]:
        sheet_date_meta = extract_date_from_sheet(sheet_name, with_year_hint=True)
        if not sheet_date_meta:
            return None, None
        if isinstance(sheet_date_meta, dict):
            return sheet_date_meta.get("date"), sheet_date_meta.get("year_hint")
        return sheet_date_meta, None

    def _load_sheet_sample_rows(
        self,
        sheet: Any,
        sheet_name: str,
        strict_io: bool = False,
    ) -> tuple[Optional[List[Any]], bool]:
        use_to_python = False
        try:
            rows_sample = []
            for idx, row in enumerate(sheet.iter_rows()):
                rows_sample.append(row)
                if idx >= MAX_HEADER_SCAN_ROWS - 1:
                    break
            return rows_sample, use_to_python
        except Exception as iter_err:
            logger.debug(
                f"iter_rows failed for sheet {sheet_name} with {type(iter_err).__name__}: {iter_err}. "
                f"Falling back to to_python()."
            )

        use_to_python = True
        try:
            rows_sample = sheet.to_python()[:MAX_HEADER_SCAN_ROWS]
            return rows_sample, use_to_python
        except Exception as e:
            if strict_io:
                raise
            logger.debug(f"Could not read sheet {sheet_name}: {e}")
            return None, use_to_python

    def _activate_header_state(
        self,
        row: List[Any],
        i: int,
        sheet_name: str,
        best_header_idx: Optional[int],
        best_col_map: Optional[Dict[str, int]],
        best_structure_kind: Optional[str],
        best_structure_reason: Optional[str],
    ) -> Optional[
        tuple[
            Dict[str, int],
            tuple[tuple[str, int], ...],
            Optional[int],
            Optional[int],
            Optional[int],
            bool,
            Optional[str],
            Optional[str],
        ]
    ]:
        if best_header_idx is None or i != best_header_idx:
            return None

        tmp_map, _used_aliases = self._map_columns(row)
        active_col_map = tmp_map or best_col_map
        if not active_col_map:
            return None

        active_col_items = tuple(active_col_map.items())
        amount_idx = active_col_map.get("amount")
        commission_idx = active_col_map.get("commission")
        total_idx = active_col_map.get("total")
        logger.debug(f"DEBUG: Found header in {sheet_name} row {i + 1}: {active_col_map}")

        structure_kind, structure_reason = self._classify_header_structure(row, active_col_map)
        current_warning_kind = structure_kind or best_structure_kind
        current_warning_reason = structure_reason or best_structure_reason
        current_is_warning = current_warning_kind == "hard_structure"

        return (
            active_col_map,
            active_col_items,
            amount_idx,
            commission_idx,
            total_idx,
            current_is_warning,
            current_warning_kind,
            current_warning_reason,
        )

    def _iter_sheet_rows_safe(
        self,
        sheet: Any,
        use_to_python: bool,
        sheet_name: str,
        strict_io: bool = False,
    ) -> Iterator[tuple[int, Any]]:
        row_iterator = enumerate(sheet.to_python() if use_to_python else sheet.iter_rows())
        while True:
            try:
                yield next(row_iterator)
            except StopIteration:
                return
            except Exception as second_pass_err:
                if strict_io:
                    raise
                logger.warning(
                    f"Error during second pass in sheet {sheet_name}: "
                    f"{type(second_pass_err).__name__} - {second_pass_err}"
                )
                return

    def _extract_rows_after_header(
        self,
        sheet: Any,
        use_to_python: bool,
        sheet_name: str,
        f_path_abs: str,
        file_basename: str,
        sheet_date: str,
        sheet_year_hint: Any,
        best_header_idx: Optional[int],
        best_col_map: Optional[Dict[str, int]],
        best_structure_kind: Any,
        best_structure_reason: Any,
        all_rows: List[Dict[str, Any]],
        *,
        strict_io: bool,
    ) -> None:
        active_col_map = None
        active_col_items: tuple[tuple[str, int], ...] = ()
        amount_idx = None
        commission_idx = None
        total_idx = None
        current_is_warning = False
        current_warning_kind = None
        current_warning_reason = None

        for i, row in self._iter_sheet_rows_safe(sheet, use_to_python, sheet_name, strict_io=strict_io):
            if not self._row_has_values(row):
                continue
            if not active_col_map:
                header_state = self._activate_header_state(
                    row, i, sheet_name, best_header_idx, best_col_map, best_structure_kind, best_structure_reason
                )
                if header_state:
                    (
                        active_col_map, active_col_items, amount_idx, commission_idx,
                        total_idx, current_is_warning, current_warning_kind, current_warning_reason,
                    ) = header_state
                continue
            if self._is_trash_row(row):
                self._record_data_loss(
                    source=f_path_abs, kind="trash_filter", reason="row matched trash keyword",
                    row_index=i + 1, sheet=sheet_name,
                )
                continue
            payload = self._build_data_row_payload(
                row, i, sheet_name, f_path_abs, sheet_date, sheet_year_hint, active_col_items,
                amount_idx, commission_idx, total_idx, current_is_warning,
                current_warning_kind, current_warning_reason, file_basename,
            )
            if payload is None:
                continue
            try:
                all_rows.append(payload)
            except Exception as ve:
                logger.debug(f"Row {i + 1} in {sheet_name} failed: {ve}")

    def _process_workbook_sheet(
        self,
        wb: CalamineWorkbook,
        sheet_name: str,
        f_path_abs: str,
        file_basename: str,
        header_search_terms: List[tuple[str, ...]],
        all_rows: List[Dict[str, Any]],
        target_date_str: Optional[str] = None,
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
        strict_io: bool = False,
    ) -> None:
        if self._should_skip_sheet(sheet_name):
            return
        sheet_date, sheet_year_hint = self._unpack_sheet_date_meta(sheet_name)
        if not sheet_date:
            logger.debug(f"Skipping sheet {sheet_name}: no date found")
            return
        if not sheet_date_matches_scope(
            sheet_date, target_date_str=target_date_str, start_date_str=start_date_str, end_date_str=end_date_str
        ):
            return
        try:
            sheet = wb.get_sheet_by_name(sheet_name)
        except Exception as e:
            if strict_io:
                raise
            logger.debug(f"Could not load sheet {sheet_name}: {e}")
            return

        rows_sample, use_to_python = self._load_sheet_sample_rows(sheet, sheet_name, strict_io=strict_io)
        if not rows_sample:
            return
        best_header_idx, best_col_map, best_structure_kind, best_structure_reason, standard_keys, max_score = (
            self._find_best_header_candidate(rows_sample, header_search_terms)
        )
        if not standard_keys:
            logger.debug(f"No headers found in sheet {sheet_name} (max score: {max_score})")
            return

        self._extract_rows_after_header(
            sheet, use_to_python, sheet_name, f_path_abs, file_basename, sheet_date, sheet_year_hint,
            best_header_idx, best_col_map, best_structure_kind, best_structure_reason, all_rows, strict_io=strict_io,
        )

    @staticmethod
    def _cleanup_temp_file(temp_file: Optional[str]) -> None:
        if temp_file and os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except Exception:
                logger.debug("Failed to remove temp file %s", temp_file, exc_info=True)

    def read(
        self,
        file_path: Path,
        strict_io: bool = False,
        target_date_str: Optional[str] = None,
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Прочитать все листы файла и вернуть список строк.

        Алгоритм:
        1. Для сетевых файлов — создать локальную копию
        2. Первый проход (первые 6000 строк) — найти заголовки
        3. Второй проход — извлечь данные с маппингом
        """
        all_rows: List[Dict[str, Any]] = []
        f_path_abs = os.path.abspath(str(file_path))
        file_basename = os.path.basename(f_path_abs)
        self._current_file_path = f_path_abs
        header_search_terms = self._header_search_terms

        try:
            target_path, temp_file = get_local_copy(f_path_abs, self.drive_letters)
        except (OSError, IOError, PermissionError) as e:
            if strict_io:
                raise
            logger.error(f"Calamine error {f_path_abs}: {e}")
            return all_rows
        except Exception as e:
            if strict_io:
                raise
            logger.error(f"Calamine error {f_path_abs}: {e}")
            return all_rows

        # Validate file signature (Magic Bytes)
        try:
            with open(target_path, "rb") as f:
                header_bytes = f.read(4)
            if header_bytes != b"PK\x03\x04":
                raise ValueError("Invalid file signature: expected Excel ZIP archive (XLSX)")
        except Exception as sig_err:
            self._cleanup_temp_file(temp_file)
            if strict_io:
                raise
            logger.error(f"File signature validation failed for {f_path_abs}: {sig_err}")
            return all_rows

        try:
            wb = CalamineWorkbook.from_path(target_path)
            try:
                for sheet_name in wb.sheet_names:
                    self._process_workbook_sheet(
                        wb,
                        sheet_name,
                        f_path_abs,
                        file_basename,
                        header_search_terms,
                        all_rows,
                        target_date_str=target_date_str,
                        start_date_str=start_date_str,
                        end_date_str=end_date_str,
                        strict_io=strict_io,
                    )
            finally:
                wb.close()

        except Exception as e:
            if strict_io:
                raise
            logger.error(f"Calamine error {f_path_abs}: {e}")
        finally:
            self._cleanup_temp_file(temp_file)

        return all_rows
