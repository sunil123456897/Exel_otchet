"""Чтение произвольных таблиц (Excel/CSV): инспекция листов и строк.

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

from core.domain.utils_helpers import to_decimal
from core.infra.universal_mapping.model import (
    UniversalRow,
    clean_str,
)

_NAME_KEYWORDS = (
    "контрагент",
    "клиент",
    "покупатель",
    "плательщик",
    "получатель",
    "наименование",
    "партнер",
    "организация",
    "фио",
    "заказчик",
    "исполнитель",
    "customer",
    "client",
    "vendor",
    "name",
    "company",
    "counterparty",
    "товар",
    "номенклатура",
)

_AMOUNT_KEYWORDS = (
    "сумма",
    "amount",
    "итог",
    "total",
    "к оплате",
    "выручка",
    "дебет",
    "кредит",
    "стоимость",
    "цена",
    "цена_с_ндс",
    "руб",
    "rub",
    "sum",
    "price",
    "перечислено",
    "поступило",
)

_ID_KEYWORDS = (
    "номер",
    "номер_заказа",
    "номер_документа",
    "id",
    "order_id",
    "договор",
    "заказ",
    "инн",
    "счет",
    "код",
    "артикул",
    "number",
    "doc_no",
    "posting_number",
)

_DATE_KEYWORDS = (
    "дата",
    "date",
    "период",
    "время",
    "time",
    "created",
    "created_at",
    "дата_платежа",
    "дата_заказа",
    "datetime",
    "timestamp",
)


def _is_pure_num(val: Any) -> bool:
    if isinstance(val, (int, float, Decimal)):
        return True
    if isinstance(val, str):
        v = val.strip().replace(" ", "").replace(",", ".")
        try:
            float(v)
            return True
        except ValueError:
            return False
    return False


def inspect_table_headers(
    file_path: Path, sheet_name: Optional[str] = None
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    """Inspect sheets and columns of an Excel / CSV file."""
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"Файл не найден: {p}")

    ext = p.suffix.lower()
    if ext == ".csv":
        return _inspect_csv(p)
    return _inspect_excel(p, sheet_name)


def _read_csv_lines(path: Path) -> Tuple[str, List[str]]:
    """Read CSV content with automatic encoding detection and fallback."""
    content: Optional[str] = None
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            with open(path, "r", encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, OSError):
            continue
    if content is None:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            content = f.read()

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return ",", []

    first_line = lines[0]
    delim = (
        ";"
        if first_line.count(";") > first_line.count(",")
        else ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    )
    return delim, lines


def _inspect_csv(path: Path) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    delim, lines = _read_csv_lines(path)
    if not lines:
        return ["Лист 1"], [], []

    reader = csv.reader(lines, delimiter=delim)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return ["Лист 1"], [], []

    headers = [str(c).strip() for c in rows[0]]
    sample_rows: List[Dict[str, Any]] = []
    for r in rows[1:6]:
        sample_rows.append({headers[i]: r[i] if i < len(r) else "" for i in range(len(headers))})
    return ["Лист 1"], headers, sample_rows


def _extract_headers_and_sample(
    raw_rows: List[List[Any]], header_idx: int
) -> Tuple[List[str], List[Dict[str, Any]]]:
    raw_headers = raw_rows[header_idx]
    headers = [
        str(h).strip() if (h is not None and str(h).strip()) else f"Колонка {i + 1}"
        for i, h in enumerate(raw_headers)
    ]
    sample_rows = [
        {headers[i]: r[i] if i < len(r) else "" for i in range(len(headers))}
        for r in raw_rows[header_idx + 1 : header_idx + 6]
    ]
    return headers, sample_rows


def _detect_best_header_row(raw_rows: List[List[Any]]) -> int:
    best_idx = 0
    max_valid = 0
    for idx in range(min(6, len(raw_rows))):
        valid_cells = sum(
            1 for c in raw_rows[idx] if c is not None and str(c).strip() and not _is_pure_num(c)
        )
        if valid_cells > max_valid:
            max_valid = valid_cells
            best_idx = idx
    return best_idx


def _inspect_excel_calamine(
    path: Path, sheet_name: Optional[str]
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    import python_calamine

    workbook = python_calamine.CalamineWorkbook.from_path(str(path))
    sheet_names = workbook.sheet_names
    target_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
    raw_rows = workbook.get_sheet_by_name(target_sheet).to_python()
    if not raw_rows:
        return sheet_names, [], []
    header_idx = _detect_best_header_row(raw_rows)
    headers, sample_rows = _extract_headers_and_sample(raw_rows, header_idx)
    return sheet_names, headers, sample_rows


def _inspect_excel_openpyxl(
    path: Path, sheet_name: Optional[str]
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet_names = wb.sheetnames
        target_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
        rows = [list(r) for r in wb[target_sheet].iter_rows(values_only=True)]
        if not rows:
            return sheet_names, [], []
        header_idx = _detect_best_header_row(rows)
        headers, sample_rows = _extract_headers_and_sample(rows, header_idx)
        return sheet_names, headers, sample_rows
    finally:
        wb.close()


def _inspect_excel(
    path: Path, sheet_name: Optional[str] = None
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    try:
        return _inspect_excel_calamine(path, sheet_name)
    except Exception:
        return _inspect_excel_openpyxl(path, sheet_name)


def _matches_any_keyword(normalized_text: str, keywords: tuple[str, ...]) -> bool:
    """Check if normalized text contains any of the keywords."""
    return any(kw in normalized_text for kw in keywords)


def auto_detect_columns(columns: List[str]) -> Dict[str, Optional[str]]:
    """Automatically detect Name, Amount, ID, and Date columns from header names."""
    detected: Dict[str, Optional[str]] = {
        "name_col": None,
        "amount_col": None,
        "id_col": None,
        "date_col": None,
    }

    for col in columns:
        c_norm = col.lower().replace("_", " ").replace("-", " ").strip()

        if not detected["amount_col"] and _matches_any_keyword(c_norm, _AMOUNT_KEYWORDS):
            detected["amount_col"] = col
        if not detected["name_col"] and _matches_any_keyword(c_norm, _NAME_KEYWORDS):
            detected["name_col"] = col
        if not detected["id_col"] and _matches_any_keyword(c_norm, _ID_KEYWORDS):
            detected["id_col"] = col
        if not detected["date_col"] and _matches_any_keyword(c_norm, _DATE_KEYWORDS):
            detected["date_col"] = col

    return detected


def _read_excel_openpyxl_rows(path: Path, sheet_name: Optional[str]) -> List[Dict[str, Any]]:
    wb_ox = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if not wb_ox.sheetnames:
            return []
        target_sheet = sheet_name if sheet_name in wb_ox.sheetnames else wb_ox.sheetnames[0]
        rows_ox = [list(r) for r in wb_ox[target_sheet].iter_rows(values_only=True)]
        if not rows_ox:
            return []
        header_idx = _detect_best_header_row(rows_ox)
        ox_headers, _ = _extract_headers_and_sample(rows_ox, header_idx)
        return [
            {ox_headers[i]: r_ox[i] if i < len(r_ox) else "" for i in range(len(ox_headers))}
            for r_ox in rows_ox[header_idx + 1 :]
        ]
    finally:
        wb_ox.close()


def _read_excel_raw_rows(
    path: Path, sheet_name: Optional[str], headers: List[str]
) -> List[Dict[str, Any]]:
    """Read raw Excel sheet rows into list of dictionaries."""
    try:
        import python_calamine

        wb_cal = python_calamine.CalamineWorkbook.from_path(str(path))
        if not wb_cal.sheet_names:
            return []
        target_sheet = sheet_name if sheet_name in wb_cal.sheet_names else wb_cal.sheet_names[0]
        raw_matrix = wb_cal.get_sheet_by_name(target_sheet).to_python()
        if not raw_matrix:
            return []

        header_idx = _detect_best_header_row(raw_matrix)
        return [
            {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
            for row in raw_matrix[header_idx + 1 :]
        ]
    except Exception:
        return _read_excel_openpyxl_rows(path, sheet_name)


def _convert_row_to_universal(
    idx: int,
    r: Dict[str, Any],
    name_col: Optional[str],
    amount_col: str,
    id_col: Optional[str],
    date_col: Optional[str],
) -> Optional[UniversalRow]:
    """Convert raw dictionary row to UniversalRow or return None if empty."""
    raw_amt = r.get(amount_col) if amount_col else "0"
    try:
        amt = to_decimal(raw_amt)
    except Exception:
        amt = Decimal("0.00")

    name = clean_str(r.get(name_col)) if name_col else ""
    id_str = clean_str(r.get(id_col)) if id_col else ""
    raw_date = r.get(date_col) if date_col else ""
    date_str = str(raw_date)[:10] if raw_date else ""

    if not id_str and not name and amt == Decimal("0.00"):
        return None

    return UniversalRow(
        raw_index=idx,
        id_val=id_str,
        name_val=name,
        amount_val=amt,
        date_val=date_str,
        extra_data=r,
    )


def read_table_as_universal_rows(
    file_path: Path,
    sheet_name: Optional[str],
    name_col: Optional[str],
    amount_col: str,
    id_col: Optional[str] = None,
    date_col: Optional[str] = None,
) -> List[UniversalRow]:
    """Read any table into standardized UniversalRow objects with fail-safe error handling."""
    p = Path(file_path)
    raw_data: List[Dict[str, Any]] = []

    if p.suffix.lower() == ".csv":
        delim, lines = _read_csv_lines(p)
        if lines:
            reader = csv.DictReader(lines, delimiter=delim)
            raw_data = [dict(row) for row in reader]
    else:
        _, headers, _ = inspect_table_headers(p, sheet_name)
        raw_data = _read_excel_raw_rows(p, sheet_name, headers)

    universal_rows: List[UniversalRow] = []
    for idx, r in enumerate(raw_data, start=2):
        row_obj = _convert_row_to_universal(idx, r, name_col, amount_col, id_col, date_col)
        if row_obj is not None:
            universal_rows.append(row_obj)

    return universal_rows
