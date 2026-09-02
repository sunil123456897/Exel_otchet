"""Statement parser and normalization helpers for RschEngine."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from python_calamine import CalamineWorkbook

from core.domain.data_loss_log import record_loss
from core.domain.normalization import parse_decimal
from core.infra.utils import get_local_copy

KNOWN_HEADERS: tuple[str, ...] = (
    "дата",
    "число",
    "контрагент",
    "клиент",
    "плательщик",
    "получатель",
    "заказчик",
    "приход",
    "расход",
    "комиссия",
    "итого",
    "транзит",
    "исполнитель",
    "куратор",
    "комментарий",
    "назначение",
    "р/с",
    "счет",
    "счёт",
)


def normalize_col_name(val: Any) -> str:
    return str(val or "").strip().lower().replace("\n", " ").replace("\r", " ")


def map_headers(row: Sequence[Any]) -> Dict[str, int]:
    col_map: Dict[str, int] = {}
    for idx, cell in enumerate(row):
        norm = normalize_col_name(cell)
        if not norm:
            continue
        if ("дата" in norm or "число" in norm) and "date" not in col_map:
            col_map["date"] = idx
        elif ("клиент" in norm or "заказчик" in norm) and "customer" not in col_map:
            col_map["customer"] = idx
        elif (
            "контрагент" in norm or "плательщик" in norm or "получатель" in norm
        ) and "contractor" not in col_map:
            col_map["contractor"] = idx
        elif "приход" in norm and "income" not in col_map:
            col_map["income"] = idx
        elif "расход" in norm and "expense" not in col_map:
            col_map["expense"] = idx
        elif "комисс" in norm and "commission" not in col_map:
            col_map["commission"] = idx
        elif "итого" in norm and "total" not in col_map:
            col_map["total"] = idx
        elif "транзит" in norm and "transit" not in col_map:
            col_map["transit"] = idx
        elif ("исполнит" in norm or "куратор" in norm) and "executor" not in col_map:
            col_map["executor"] = idx
        elif ("коммент" in norm or "назначен" in norm) and "comment" not in col_map:
            col_map["comment"] = idx
        elif ("р/с" in norm or "счет" in norm or "счёт" in norm) and "account" not in col_map:
            col_map["account"] = idx
    return col_map


def find_header_row(sheet_data: Sequence[Sequence[Any]]) -> Optional[tuple[int, Dict[str, int]]]:
    max_scan = min(len(sheet_data), 35)
    for r_idx in range(max_scan):
        row = sheet_data[r_idx]
        if not row or not any(row):
            continue
        col_map = map_headers(row)
        if ("income" in col_map or "expense" in col_map) and "date" in col_map:
            return r_idx, col_map
    return None


def parse_date_soft(val: Any) -> Optional[datetime.date]:
    if val is None:
        return None
    if isinstance(val, datetime.date) and not isinstance(val, datetime.datetime):
        return val
    if isinstance(val, datetime.datetime):
        return val.date()
    if isinstance(val, (int, float)):
        try:
            base_date = datetime.date(1899, 12, 30)
            return base_date + datetime.timedelta(days=int(val))
        except (ValueError, OverflowError):
            return None
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def parse_row_record(
    row: Sequence[Any],
    col_map: Dict[str, int],
    file_path: Path,
    sheet_name: str,
    filter_mode: str,
    start_d: Optional[datetime.date],
    end_d: Optional[datetime.date],
) -> tuple[Optional[Dict[str, Any]], bool]:
    def get_val(key: str) -> Any:
        idx = col_map.get(key)
        return row[idx] if (idx is not None and idx < len(row)) else None

    date_val = get_val("date")
    date_obj = parse_date_soft(date_val)
    if date_obj is None and filter_mode != "all":
        return None, True

    if filter_mode == "day" and start_d is not None and date_obj != start_d:
        return None, False
    if (
        filter_mode == "period"
        and start_d is not None
        and end_d is not None
        and date_obj is not None
    ):
        if not (start_d <= date_obj <= end_d):
            return None, False

    inc_dec = parse_decimal(get_val("income"), quantize_cents=True, default_zero=True)
    exp_dec = parse_decimal(get_val("expense"), quantize_cents=True, default_zero=True)
    comm_dec = parse_decimal(get_val("commission"), quantize_cents=True, default_zero=True)
    tot_dec = parse_decimal(get_val("total"), quantize_cents=True, default_zero=True)
    tran_dec = parse_decimal(get_val("transit"), quantize_cents=True, default_zero=True)

    cust_str = str(get_val("customer") or "").strip()
    contr_str = str(get_val("contractor") or "").strip()
    exec_str = str(get_val("executor") or "").strip()
    comm_str = str(get_val("comment") or "").strip()
    acct_str = str(get_val("account") or "").strip()

    is_unmapped = False
    if not cust_str and not contr_str:
        is_unmapped = True
        record_loss(
            source=f"{file_path.name}:{sheet_name}",
            kind="unmapped_rsch_row",
            reason="Строка выписки без указания клиента/контрагента",
            original_value=str(row),
        )

    date_str = date_obj.strftime("%d.%m.%Y") if date_obj else str(date_val or "")
    record: Dict[str, Any] = {
        "date": date_str,
        "date_obj": date_obj,
        "executor": exec_str,
        "customer": cust_str,
        "contractor": contr_str,
        "comment": comm_str,
        "income": inc_dec,
        "expense": exp_dec,
        "commission": comm_dec,
        "total": tot_dec,
        "transit": tran_dec,
        "account": acct_str,
        "source": file_path.name,
        "sheet": sheet_name,
    }
    return record, is_unmapped


def read_workbook_statements(
    file_path: Path,
    filter_mode: str,
    start_d: Optional[datetime.date],
    end_d: Optional[datetime.date],
) -> tuple[List[Dict[str, Any]], int]:
    local_path, _ = get_local_copy(str(file_path), drive_letters=("Q", "Z"))
    p = Path(local_path)
    rows: List[Dict[str, Any]] = []
    unmapped = 0

    try:
        wb = CalamineWorkbook.from_path(str(p))
        for sheet_name in wb.sheet_names:
            sheet_data = wb.get_sheet_by_name(sheet_name).to_python()
            if not sheet_data or len(sheet_data) < 2:
                continue
            header_info = find_header_row(sheet_data)
            if header_info is None:
                continue
            h_idx, col_map = header_info
            for r_idx in range(h_idx + 1, len(sheet_data)):
                row_raw = sheet_data[r_idx]
                if not row_raw or not any(row_raw):
                    continue
                rec, was_unmapped = parse_row_record(
                    row_raw,
                    col_map,
                    file_path,
                    sheet_name,
                    filter_mode,
                    start_d,
                    end_d,
                )
                if was_unmapped:
                    unmapped += 1
                if rec is not None:
                    rows.append(rec)
    except Exception:
        import openpyxl

        wb_fallback = openpyxl.load_workbook(str(p), data_only=True, read_only=True)
        for s_name in wb_fallback.sheetnames:
            ws = wb_fallback[s_name]
            raw_rows = [list(r) for r in ws.iter_rows(values_only=True)]
            if not raw_rows or len(raw_rows) < 2:
                continue
            header_info = find_header_row(raw_rows)
            if header_info is None:
                continue
            h_idx, col_map = header_info
            for r_idx in range(h_idx + 1, len(raw_rows)):
                fallback_row = raw_rows[r_idx]
                if not fallback_row or not any(fallback_row):
                    continue
                rec, was_unmapped = parse_row_record(
                    fallback_row,
                    col_map,
                    file_path,
                    s_name,
                    filter_mode,
                    start_d,
                    end_d,
                )
                if was_unmapped:
                    unmapped += 1
                if rec is not None:
                    rows.append(rec)
        wb_fallback.close()

    return rows, unmapped
