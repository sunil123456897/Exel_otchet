from __future__ import annotations
import logging
from typing import Any, Optional
from openpyxl.worksheet.worksheet import Worksheet
from core.domain.amount_soft import to_decimal_soft
from core.infra.excel_hyperlinks import (
    extract_hyperlink_formula_parts,
    sanitize_external_hyperlink,
)
from ._types import MasterReconciliationRow, RschReconciliationRow, ReconciliationRow

_log = logging.getLogger(__name__)
from ._utils import (
    _normalize_text,
    _is_total_row,
    _is_excluded_customer,
    _is_filter_header,
    _is_excluded_master_filter,
    _is_excluded_master_header,
    _is_excluded_rsch_comment,
    _excel_safe_text,
    _MASTER_HEADER_ALIASES,
)
from ._score import (
    _score_pair as _score_pair,
    _pair_reason as _pair_reason,
    _build_reconciliation_rows as _build_reconciliation_rows,
    _cooccurrence_upgrade as _cooccurrence_upgrade,
    _suppress_rsch_rows_matched_by_excluded_master_filters as _suppress_rsch_rows_matched_by_excluded_master_filters,
)


def _sheet_source(ws: Worksheet) -> str:
    """Stable source identifier for a worksheet.

    openpyxl does not retain the on-disk file path after ``load_workbook``
    (``Workbook.path`` is the in-archive path ``/xl/workbook.xml``), so we
    key data-loss entries on the sheet title. The reconciliation callers
    already pass the on-disk paths to ``build_*_reconciliation_report``,
    which is where the broader context lives.
    """
    return f"reconciliation:{ws.title}"


def _header_map(ws: Worksheet, *, prefer_last: bool = False) -> dict[str, int]:
    headers: dict[str, int] = {}
    for col_idx in range(1, ws.max_column + 1):
        value = ws.cell(1, col_idx).value
        if value in (None, ""):
            continue
        header = str(value).strip()
        if prefer_last or header not in headers:
            headers[header] = col_idx
    return headers


def _master_output_headers(ws: Worksheet) -> list[str]:
    headers: list[str] = []
    for col_idx in range(1, ws.max_column + 1):
        value = ws.cell(1, col_idx).value
        if value in (None, "") or _is_filter_header(value) or _is_excluded_master_header(value):
            continue
        headers.append(_excel_safe_text(str(value).strip()))
    return headers


def _header_index(
    headers: dict[str, int],
    header: str,
    *,
    required: bool = True,
) -> int | None:
    aliases = _MASTER_HEADER_ALIASES.get(header, (header,))
    for alias in aliases:
        if alias in headers:
            return headers[alias]

    normalized_headers = {_normalize_text(key): value for key, value in headers.items()}
    for alias in aliases:
        normalized_alias = _normalize_text(alias)
        if normalized_alias in normalized_headers:
            return normalized_headers[normalized_alias]

    if required:
        raise KeyError(header)
    return None


def _require_header(
    headers: dict[str, int],
    header: str,
    sheet_title: str,
) -> int:
    """Найти колонку РСЧ-листа или бросить понятную ошибку про формат.

    Прямой доступ ``headers["Приход"]`` на «чужом» РСЧ-файле падал
    голым KeyError('Приход') и ронял всю сверку без объяснения.
    """
    col = _header_index(headers, header, required=False)
    if col is None:
        raise ValueError(
            f"Лист '{sheet_title}' РСЧ-файла не распознан: не найдена "
            f"колонка '{header}'. Проверьте формат выписки."
        )
    return col


def _master_cell_value(
    ws: Worksheet,
    row_idx: int,
    headers: dict[str, int],
    header: str,
) -> Any:
    col_idx = _header_index(headers, header, required=False)
    if col_idx is None:
        return None
    return _cell_display_value(ws, row_idx, col_idx)


def _cell_hyperlink_target(ws: Worksheet, row_idx: int, col_idx: int) -> str | None:
    formula_parts = extract_hyperlink_formula_parts(ws.cell(row_idx, col_idx).value)
    if formula_parts is not None:
        # Untrusted input workbook — strip external URL schemes before the
        # target is copied into the generated report (see sanitize docstring).
        sanitized: str | None = sanitize_external_hyperlink(formula_parts[0])
        return sanitized
    hyperlink = ws.cell(row_idx, col_idx).hyperlink
    if hyperlink is None:
        return None
    target = hyperlink.target or hyperlink.location
    if target is None:
        return None
    sanitized_target: str | None = sanitize_external_hyperlink(target.split("#", 1)[0])
    return sanitized_target


def _cell_display_value(ws: Worksheet, row_idx: int, col_idx: int) -> Any:
    value = ws.cell(row_idx, col_idx).value
    formula_parts = extract_hyperlink_formula_parts(value)
    if formula_parts is not None:
        return formula_parts[1]
    return value


def _collect_master_rows(
    ws: Worksheet,
) -> tuple[list[str], list[MasterReconciliationRow], list[MasterReconciliationRow]]:
    headers = _header_map(ws)
    output_headers = _master_output_headers(ws)
    source_col = _header_index(headers, "Источник")
    customer_col = _header_index(headers, "ЗАКАЗЧИК")
    executor_col = _header_index(headers, "ИСПОЛНИТЕЛЬ")
    income_col = _header_index(headers, "Приход")
    expense_col = _header_index(headers, "Расход")
    # The required=True columns above already raised on a missing header;
    # assert so mypy narrows int | None → int for the cell accesses below.
    assert source_col is not None
    assert customer_col is not None
    assert executor_col is not None
    assert income_col is not None
    assert expense_col is not None
    filter_col = _header_index(headers, "Фильтры", required=False)
    rows: list[MasterReconciliationRow] = []
    excluded_rows: list[MasterReconciliationRow] = []
    zero_amount_text_rows = 0
    for row_idx in range(2, ws.max_row + 1):
        source = _cell_display_value(ws, row_idx, source_col)
        if _is_total_row(source):
            continue
        customer = str(ws.cell(row_idx, customer_col).value or "").strip()
        executor = str(ws.cell(row_idx, executor_col).value or "").strip()
        if not customer and not executor:
            continue
        income = to_decimal_soft(
            ws.cell(row_idx, income_col).value,
            sheet=ws.title,
            row_index=row_idx,
            field="Приход",
            source=_sheet_source(ws),
            error_label="Некорректное числовое значение в сверке",
            kind="reconciliation_amount_parse",
            reason="Некорректное числовое значение в сверке; строка пропущена",
        )
        expense = to_decimal_soft(
            ws.cell(row_idx, expense_col).value,
            sheet=ws.title,
            row_index=row_idx,
            field="Расход",
            source=_sheet_source(ws),
            error_label="Некорректное числовое значение в сверке",
            kind="reconciliation_amount_parse",
            reason="Некорректное числовое значение в сверке; строка пропущена",
        )
        if income == 0 and expense == 0:
            # A row WITH customer/executor text but no amounts is suspicious:
            # the dominant cause is a source saved without cached formula
            # values (data_only reads them as None). Count and advise once.
            zero_amount_text_rows += 1
            continue
        values = [_master_cell_value(ws, row_idx, headers, header) for header in output_headers]
        row = MasterReconciliationRow(
            values=values,
            source=source,
            source_link=_cell_hyperlink_target(ws, row_idx, source_col),
            customer=customer,
            executor=executor,
            income=income,
            expense=expense,
            row_index=row_idx,
        )
        if filter_col is not None and _is_excluded_master_filter(
            _cell_display_value(ws, row_idx, filter_col)
        ):
            excluded_rows.append(row)
        else:
            rows.append(row)
    if zero_amount_text_rows:
        _log.warning(
            "Сверка: %d строк(и) на листе '%s' имеют заказчика/исполнителя, "
            "но нулевые Приход/Расход и пропущены. Если это неожиданно, источник "
            "может содержать формулы без кешированных значений — пересохраните "
            "файл в Excel (режим чтения data_only видит только кеш формул).",
            zero_amount_text_rows,
            ws.title,
        )
    return output_headers, rows, excluded_rows


def _collect_rsch_rows(ws: Worksheet) -> list[RschReconciliationRow]:
    headers = _header_map(ws, prefer_last=True)
    rows: list[RschReconciliationRow] = []
    zero_amount_rows = 0
    for row_idx in range(2, ws.max_row + 1):
        first = ws.cell(row_idx, 1).value
        if _is_total_row(first):
            continue
        income = to_decimal_soft(
            ws.cell(row_idx, _require_header(headers, "Приход", ws.title)).value,
            sheet=ws.title,
            row_index=row_idx,
            field="Приход",
            source=_sheet_source(ws),
            error_label="Некорректное числовое значение в сверке",
            kind="reconciliation_amount_parse",
            reason="Некорректное числовое значение в сверке; строка пропущена",
        )
        expense = to_decimal_soft(
            ws.cell(row_idx, _require_header(headers, "Расход", ws.title)).value,
            sheet=ws.title,
            row_index=row_idx,
            field="Расход",
            source=_sheet_source(ws),
            error_label="Некорректное числовое значение в сверке",
            kind="reconciliation_amount_parse",
            reason="Некорректное числовое значение в сверке; строка пропущена",
        )
        if income == 0 and expense == 0:
            zero_amount_rows += 1
            continue
        customer = str(
            ws.cell(row_idx, _require_header(headers, "ЗАКАЗЧИК", ws.title)).value or ""
        ).strip()
        if _is_excluded_customer(customer):
            continue
        comment = str(
            ws.cell(row_idx, _require_header(headers, "Комментарий", ws.title)).value or ""
        ).strip()
        if _is_excluded_rsch_comment(comment):
            continue
        rows.append(
            RschReconciliationRow(
                row_id=f"{ws.title}:{row_idx}",
                executor=str(
                    ws.cell(row_idx, _require_header(headers, "ИСПОЛНИТЕЛЬ", ws.title)).value or ""
                ).strip(),
                customer=customer,
                contractor=str(
                    ws.cell(row_idx, _require_header(headers, "Контрагент", ws.title)).value or ""
                ).strip(),
                comment=comment,
                income=income,
                expense=expense,
                source_link=_cell_hyperlink_target(ws, row_idx, headers.get("Источник", 1)),
                row_index=row_idx,
            )
        )
    if zero_amount_rows:
        _log.warning(
            "Сверка (РСЧ): %d строк(и) на листе '%s' имеют нулевые Приход/Расход "
            "и пропущены. Если это неожиданно, источник может содержать формулы "
            "без кешированных значений — пересохраните файл в Excel.",
            zero_amount_rows,
            ws.title,
        )
    return rows


def _rsch_values(row: Optional[RschReconciliationRow]) -> list[Any]:
    if row is None:
        return [None, None, None, None, None, None]
    return [
        _excel_safe_text(row.executor),
        _excel_safe_text(row.customer),
        _excel_safe_text(row.contractor),
        _excel_safe_text(row.comment),
        row.income if row.income != 0 else None,
        row.expense if row.expense != 0 else None,
    ]


def _master_values(row: ReconciliationRow, master_headers: list[str]) -> list[Any]:
    target_len = len(master_headers)
    if row.master is not None:
        vals = row.master.values
        if len(vals) < target_len:
            vals = list(vals) + [None] * (target_len - len(vals))
        elif len(vals) > target_len:
            vals = vals[:target_len]
        return [_excel_safe_text(value) for value in vals]
    values: list[Any] = [None for _ in master_headers]
    if values:
        values[0] = _excel_safe_text(row.reason)
    return values
