from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side

from core.domain.utils_helpers import normalize_text


logger = logging.getLogger(__name__)

RSCH_HEADERS = [
    "ИСПОЛНИТЕЛЬ",
    "ЗАКАЗЧИК",
    "Контрагент",
    "Комментарий",
    "Приход",
    "Расход",
    "р/с",
    "Источник",
]
RSCH_TEMPLATE_HEADERS = RSCH_HEADERS

RSCH_TABLE_HEADERS = [
    "Дата",
    "ИСПОЛНИТЕЛЬ",
    "ЗАКАЗЧИК",
    "Контрагент",
    "Комментарий",
    "Приход",
    "Расход",
    "р/с",
    "Источник",
]

_REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RSCH_TEMPLATE_PATH = _REPO_ROOT / "РСЧ" / "шаблон отчета.xlsx"

_INCOME_FILL = PatternFill(start_color="FFC6EFCE", end_color="FFC6EFCE", fill_type="solid")
_EXPENSE_FILL = PatternFill(start_color="FFFFC7CE", end_color="FFFFC7CE", fill_type="solid")
_WARNING_FILL = PatternFill(start_color="FFFFFF00", end_color="FFFFFF00", fill_type="solid")
_INCOME_FONT = Font(color="FF006100", bold=True)
_EXPENSE_FONT = Font(color="FF9C0006", bold=True)
_HEADER_FILL = PatternFill(start_color="FF1F4E79", end_color="FF1F4E79", fill_type="solid")
_TOTAL_FILL = PatternFill(start_color="FFD9E1F2", end_color="FFD9E1F2", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFFFF", bold=True)
_THIN_SIDE = Side(style="thin", color="FF000000")
_MEDIUM_SIDE = Side(style="medium", color="FF000000")
_THIN_BORDER = Border(
    left=_THIN_SIDE,
    right=_THIN_SIDE,
    top=_THIN_SIDE,
    bottom=_THIN_SIDE,
)
_TOTAL_BORDER = Border(
    left=_MEDIUM_SIDE,
    right=_MEDIUM_SIDE,
    top=_MEDIUM_SIDE,
    bottom=_MEDIUM_SIDE,
)
_HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)
_TEXT_ALIGNMENT = Alignment(horizontal="left", vertical="top", wrap_text=True)
_ACCOUNT_ALIGNMENT = Alignment(horizontal="left", vertical="center")
_AMOUNT_ALIGNMENT = Alignment(horizontal="right", vertical="center")
_DATE_ALIGNMENT = Alignment(horizontal="left", vertical="center")
_DEFAULT_AMOUNT_NUMBER_FORMAT = "#,##0.00"
_SPECIAL_CUSTOMER_MARKERS = (
    "% по депозиту",
    "% по выплате",
    "комиссия",
    "налог",
    "взносы",
)
_NO_ACCOUNT_MARKERS = (
    "факторинг",
    "факторнинг",
    "вф",
    "вафт фокс",
    "гетворк",
)

# Customer labels that signal a pure expense entry (e.g. an internal cash
# withdrawal, transfer, or a category like "расход/аренда"). Such rows
# legitimately have no contractor or comment and must not be flagged. NO
# sum is required (unlike the fee/tax markers above): in real data
# "расход" is a category prefix that may start a row before the amount is
# entered — confirmed on customer data where ~2 of 2074 "расход" rows
# have no sum, and those empty ones are exactly what the customer saw
# highlighted (e.g. "расход/ан Директор").
_EXPENSE_ONLY_LABELS = ("расход",)


def _is_rsch_sheet_title(sheet_title: str) -> bool:
    normalized = normalize_text(sheet_title)
    return "рсч" in normalized and "шаблон" not in normalized


def _as_date(value: Any) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
            try:
                return datetime.strptime(stripped, fmt).date()
            except ValueError:
                continue
    return None


def _clean_executor_name(sheet_name: str) -> str:
    tokens = [token for token in str(sheet_name).strip().split() if token.lower() != "рсч"]
    cleaned = " ".join(tokens).strip()
    return (cleaned or str(sheet_name).strip()).upper()


def _cell_text_from_row(row_values: tuple[Any, ...], col_idx: Optional[int]) -> str:
    if not col_idx:
        return ""
    value = row_values[col_idx - 1] if col_idx <= len(row_values) else None
    return "" if value is None else str(value).strip()


def _pick_text(primary: str, secondary: str) -> str:
    return primary if primary else secondary


def _is_special_customer_label(customer: str) -> bool:
    normalized = normalize_text(customer)
    return any(marker in normalized for marker in _SPECIAL_CUSTOMER_MARKERS)


def _has_special_marker(row: Dict[str, Any]) -> bool:
    """Any searchable field carries a special fee/tax marker.

    Strips the customer-only restriction of _is_special_customer_label so
    the marker is recognised in contractor / comment / executor too.
    """
    searchable = " ".join(
        normalize_text(row.get(key)) for key in ("executor", "customer", "contractor", "comment")
    )
    return any(marker in searchable for marker in _SPECIAL_CUSTOMER_MARKERS)


def _is_account_optional_row(row: Dict[str, Any]) -> bool:
    searchable = " ".join(
        normalize_text(row.get(key)) for key in ("executor", "customer", "contractor", "comment")
    )
    return any(marker in searchable for marker in _NO_ACCOUNT_MARKERS)


def _is_expense_only_row(row: Dict[str, Any]) -> bool:
    """Customer field is a pure-expense label (e.g. "расход") and both
    contractor and comment are empty — the row legitimately carries only
    an expense with no contractor/comment to fill in.
    """
    customer = normalize_text(row.get("customer"))
    if not any(label in customer for label in _EXPENSE_ONLY_LABELS):
        return False
    contractor = str(row.get("contractor") or "").strip()
    comment = str(row.get("comment") or "").strip()
    return not contractor and not comment


def _is_problem_row(row: Dict[str, Any]) -> bool:
    income = row["income"]
    expense = row["expense"]
    contractor = str(row["contractor"] or "").strip()
    customer = str(row["customer"] or "").strip()
    executor = str(row["executor"] or "").strip()
    account = str(row["account"] or "").strip()

    if income != 0 and expense != 0:
        return True

    # Fee/tax rows (% по выплате, % по депозиту, комиссия, налог, взносы)
    # carry a sum and legitimately have no contractor/comment/account —
    # highlighting them was noise the customer explicitly asked to drop.
    # The marker may live in any field, not just the customer column.
    has_sum = income != 0 or expense != 0
    if has_sum and _has_special_marker(row):
        return False

    # Pure-expense entries (заказчик = "расход..." with empty контрагент and
    # комментарий) carry only an expense and legitimately have nothing to
    # fill in — the customer asked these not to be highlighted. Unlike the
    # fee/tax markers above, NO sum is required: in real data "расход" is a
    # category label that may start a row before the amount is entered
    # (confirmed on customer data: ~2 of 2074 "расход" rows have no sum,
    # and those empty ones are exactly what the customer saw highlighted).
    if _is_expense_only_row(row):
        return False

    is_getwork_customer = "гетворк" in normalize_text(customer)
    if (
        not contractor
        and customer
        and not _is_special_customer_label(customer)
        and not is_getwork_customer
    ):
        return True

    if not customer or not executor:
        return True

    if not account and not _is_account_optional_row(row):
        return True

    return bool(income == 0 and expense == 0)


def _format_source_label(source_name: str, sheet_name: str, row_idx: int) -> str:
    return f"{source_name} | {sheet_name} | строка {row_idx}"


def _display_len(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, datetime):
        return 10
    if isinstance(value, Decimal):
        return len(f"{value:,.2f}")
    if isinstance(value, (int, float)):
        return len(f"{value:,.2f}")
    return len(str(value))


def _excel_safe_text(value: Any) -> Any:
    # TD-012: delegate to the canonical implementation in
    # core.infra.excel_safety to prevent the two copies from drifting.
    from core.infra.excel_safety import excel_safe_text

    return excel_safe_text(value)


from copy import copy
from typing import Tuple
from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

_StyleSnapshot = Tuple[
    "Font",
    "PatternFill",
    "Border",
    "Alignment",
    str,  # number_format
    "Protection",
]


def _snapshot_style(src_cell: Any) -> _StyleSnapshot:
    """Capture a cell's style into hashable, reusable objects (one-time copy)."""
    return (
        copy(src_cell.font),
        copy(src_cell.fill),
        copy(src_cell.border),
        copy(src_cell.alignment),
        src_cell.number_format,
        copy(src_cell.protection),
    )


def _apply_style_snapshot(dst_cell: Any, snapshot: _StyleSnapshot) -> None:
    """Apply a previously captured style snapshot to a cell (no per-call copy)."""
    font, fill, border, align, number_format, protection = snapshot
    dst_cell.font = font
    dst_cell.fill = fill
    dst_cell.border = border
    dst_cell.alignment = align
    dst_cell.number_format = number_format
    dst_cell.protection = protection


def _ensure_header_style(ws: Worksheet, force_normalize: bool, is_table: bool = False) -> None:
    if not force_normalize:
        return
    headers = RSCH_TABLE_HEADERS if is_table else RSCH_HEADERS
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(1, col_idx)
        cell.fill = copy(_HEADER_FILL)
        cell.font = copy(_HEADER_FONT)
        cell.alignment = copy(_HEADER_ALIGNMENT)
        cell.border = copy(_THIN_BORDER)


def _ensure_comment_cell_style(cell: Cell | MergedCell) -> None:
    cell.number_format = "General"
    cell.alignment = copy(_TEXT_ALIGNMENT)
    cell.border = copy(_THIN_BORDER)


def _ensure_account_cell_style(cell: Cell | MergedCell) -> None:
    cell.number_format = "General"
    cell.alignment = copy(_ACCOUNT_ALIGNMENT)
    cell.border = copy(_THIN_BORDER)


def _ensure_amount_cell_style(cell: Cell | MergedCell, number_format: str) -> None:
    cell.number_format = number_format
    cell.alignment = copy(_AMOUNT_ALIGNMENT)
    cell.border = copy(_THIN_BORDER)


def _ensure_date_cell_style(cell: Cell | MergedCell) -> None:
    cell.alignment = copy(_DATE_ALIGNMENT)
    cell.border = copy(_THIN_BORDER)


def _normalize_legacy_data_row(
    ws_out: Worksheet, row_idx: int, amount_formats: Dict[int, str], is_table: bool = False
) -> None:
    if is_table:
        _ensure_date_cell_style(ws_out.cell(row_idx, 1))
        _ensure_comment_cell_style(ws_out.cell(row_idx, 5))
        _ensure_amount_cell_style(ws_out.cell(row_idx, 6), amount_formats[6])
        _ensure_amount_cell_style(ws_out.cell(row_idx, 7), amount_formats[7])
        _ensure_account_cell_style(ws_out.cell(row_idx, 8))
        _ensure_comment_cell_style(ws_out.cell(row_idx, 9))
    else:
        _ensure_comment_cell_style(ws_out.cell(row_idx, 4))
        _ensure_amount_cell_style(ws_out.cell(row_idx, 5), amount_formats[5])
        _ensure_amount_cell_style(ws_out.cell(row_idx, 6), amount_formats[6])
        _ensure_account_cell_style(ws_out.cell(row_idx, 7))
        _ensure_comment_cell_style(ws_out.cell(row_idx, 8))


def _ensure_total_row_style(
    ws_out: Worksheet,
    row_idx: int,
    amount_formats: Dict[int, str],
    *,
    force_normalize: bool,
    is_table: bool = False,
) -> None:
    if not force_normalize:
        return

    headers = RSCH_TABLE_HEADERS if is_table else RSCH_HEADERS
    income_col = 6 if is_table else 5
    expense_col = 7 if is_table else 6

    label = ws_out.cell(row_idx, 1)
    label.fill = copy(_TOTAL_FILL)
    label.font = Font(bold=True)
    label.border = copy(_TOTAL_BORDER)

    non_amount_cols = [c for c in range(2, len(headers) + 1) if c not in (income_col, expense_col)]
    for col_idx in non_amount_cols:
        cell = ws_out.cell(row_idx, col_idx)
        cell.fill = copy(_TOTAL_FILL)
        cell.font = Font(bold=True)
        cell.border = copy(_TOTAL_BORDER)
        cell.number_format = "General"

    for col_idx in (income_col, expense_col):
        cell = ws_out.cell(row_idx, col_idx)
        cell.fill = copy(_TOTAL_FILL)
        cell.font = Font(bold=True)
        cell.border = copy(_TOTAL_BORDER)
        cell.number_format = amount_formats[col_idx]
        cell.alignment = copy(_AMOUNT_ALIGNMENT)


def _update_column_widths(widths: dict[int, int], values: list[Any]) -> None:
    for col_idx, value in enumerate(values, start=1):
        widths[col_idx] = max(widths.get(col_idx, 0), _display_len(value))


def _apply_column_widths(
    ws_out: Worksheet,
    widths: dict[int, int],
    min_width: int = 10,
    max_width: int = 60,
) -> None:
    for col_idx in range(1, ws_out.max_column + 1):
        max_len = widths.get(col_idx, 0)
        if col_idx in (5, 6):
            max_len = max(max_len, 14)

        ws_out.column_dimensions[get_column_letter(col_idx)].width = max(
            min_width,
            min(max_width, max_len + 2),
        )


def _apply_amount_highlighting(
    ws_out: Worksheet,
    row_idx: int,
    income: Decimal,
    expense: Decimal,
    is_table: bool = False,
) -> None:
    income_col = 6 if is_table else 5
    expense_col = 7 if is_table else 6
    income_cell = ws_out.cell(row_idx, income_col)
    expense_cell = ws_out.cell(row_idx, expense_col)

    if income != 0:
        income_cell.fill = _INCOME_FILL
        income_cell.font = copy(_INCOME_FONT)

    if expense != 0:
        expense_cell.fill = _EXPENSE_FILL
        expense_cell.font = copy(_EXPENSE_FONT)


def _apply_warning_row_highlighting(
    ws_out: Worksheet, row_idx: int, is_table: bool = False
) -> None:
    headers = RSCH_TABLE_HEADERS if is_table else RSCH_HEADERS
    for col_idx in range(1, len(headers) + 1):
        ws_out.cell(row_idx, col_idx).fill = copy(_WARNING_FILL)
