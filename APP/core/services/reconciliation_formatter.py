"""Formatting and candidate collection helpers for ReconciliationEngine."""

from __future__ import annotations

import datetime
import logging
import os
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from python_calamine import CalamineWorkbook

from core.domain.data_loss_log import record_loss
from core.domain.matching import CascadeMatchSummary, MatchCandidate
from core.domain.normalization import parse_decimal
from core.domain.utils_helpers import normalize_text
from core.infra.excel import ReportSheetSpec
from core.infra.utils import get_local_copy
from core.services.rsch_parser import parse_date_soft

logger = logging.getLogger(__name__)

RECONCILIATION_HEADERS: tuple[str, ...] = (
    "Статус",
    "Причина",
    "Заказчик (Мастер)",
    "Исполнитель",
    "Сумма (Мастер)",
    "Клиент (РСЧ)",
    "Контрагент (РСЧ)",
    "Сумма (РСЧ)",
    "Разница",
    "Р/С",
)


def candidates_from_records(
    records: Sequence[Mapping[str, Any]],
    prefix: str,
) -> List[MatchCandidate]:
    candidates: List[MatchCandidate] = []
    for idx, r in enumerate(records):
        raw_cust = str(r.get("customer") or r.get("identifier") or "").strip()
        raw_contr = str(r.get("contractor") or "").strip()
        raw_exec = str(r.get("executor") or r.get("curator") or "").strip()
        ident = raw_cust or raw_contr or raw_exec
        amt = parse_decimal(
            r.get("amount") or r.get("income", 0), quantize_cents=True, default_zero=True
        )
        if amt == Decimal("0.00") and r.get("expense"):
            amt = -abs(parse_decimal(r.get("expense"), quantize_cents=True, default_zero=True))
        candidates.append(
            MatchCandidate(
                id=r.get("id", f"{prefix}_{idx}"),
                identifier=ident,
                amount=amt,
                original_record=r,
                extra_info=dict(r),
            )
        )
    return candidates


_RSCH_HEADER_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("date", ("дата", "число")),
    ("customer", ("клиент", "заказчик", "проект")),
    ("contractor", ("контрагент",)),
    ("income", ("приход",)),
    ("expense", ("расход",)),
    ("executor", ("исполнитель", "куратор")),
    ("comment", ("коммент",)),
    ("account", ("р/с", "счет")),
)

_MASTER_HEADER_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("customer", ("клиент", "заказчик", "проект")),
    ("executor", ("исполнитель", "сотрудник")),
    ("income", ("приход",)),
    ("expense", ("расход",)),
    ("source", ("источник",)),
)


def _row_has_required_groups(
    row_norm: Sequence[str], group_a: tuple[str, ...], group_b: tuple[str, ...]
) -> bool:
    has_a = any(any(tok in cell for tok in group_a) for cell in row_norm)
    has_b = any(any(tok in cell for tok in group_b) for cell in row_norm)
    return has_a and has_b


def _detect_sheet_header(
    data: List[List[Any]],
    required_a: tuple[str, ...],
    required_b: tuple[str, ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
) -> tuple[Optional[int], Dict[str, int]]:
    header_idx = None
    for r in range(min(len(data), 30)):
        row_norm = [normalize_text(c) for c in data[r] if c is not None]
        if _row_has_required_groups(row_norm, required_a, required_b):
            header_idx = r
            break
    if header_idx is None:
        return None, {}

    headers = [normalize_text(c) for c in data[header_idx]]
    col_map: Dict[str, int] = {}
    for idx, h in enumerate(headers):
        if not h:
            continue
        for key, tokens in rules:
            if any(tok in h for tok in tokens):
                col_map.setdefault(key, idx)
                break
    return header_idx, col_map


def _detect_rsch_sheet_header(data: List[List[Any]]) -> tuple[Optional[int], Dict[str, int]]:
    return _detect_sheet_header(data, ("дата", "число"), ("приход", "расход"), _RSCH_HEADER_RULES)


def _get_cell(raw_row: Sequence[Any], col_map: Mapping[str, int], key: str) -> Any:
    idx = col_map.get(key)
    if idx is None or idx < 0 or idx >= len(raw_row):
        return None
    return raw_row[idx]


def _extract_rsch_candidate(
    raw_row: List[Any],
    col_map: Dict[str, int],
    s_name: str,
    r_idx: int,
    start_d: Optional[datetime.date],
    end_d: Optional[datetime.date],
) -> Optional[MatchCandidate]:
    if not raw_row or not any(raw_row):
        return None
    d_val = _get_cell(raw_row, col_map, "date")
    d_obj = parse_date_soft(d_val)
    if d_obj is not None:
        if start_d is not None and d_obj < start_d:
            return None
        if end_d is not None and d_obj > end_d:
            return None

    inc = parse_decimal(_get_cell(raw_row, col_map, "income"), quantize_cents=True, default_zero=True)
    exp = parse_decimal(_get_cell(raw_row, col_map, "expense"), quantize_cents=True, default_zero=True)
    amt = inc if inc != Decimal("0.00") else -abs(exp)

    cust = str(_get_cell(raw_row, col_map, "customer") or "").strip()
    contr = str(_get_cell(raw_row, col_map, "contractor") or "").strip()
    exec_name = str(_get_cell(raw_row, col_map, "executor") or "").strip()
    acct = str(_get_cell(raw_row, col_map, "account") or "").strip()
    comm = str(_get_cell(raw_row, col_map, "comment") or "").strip()

    ident = cust or contr or exec_name
    return MatchCandidate(
        id=f"rsch_{s_name}_{r_idx}",
        identifier=ident,
        amount=amt,
        original_record=raw_row,
        extra_info={
            "customer": cust,
            "contractor": contr,
            "executor": exec_name,
            "account": acct,
            "comment": comm,
            "sheet": s_name,
            "date": str(d_val or ""),
        },
    )


def collect_rsch_candidates_from_file(
    rsch_path: Path,
    start_d: Optional[datetime.date] = None,
    end_d: Optional[datetime.date] = None,
    drive_letters: tuple[str, ...] = ("Q", "Z"),
) -> List[MatchCandidate]:
    local_path, tmp_cleanup = get_local_copy(str(rsch_path), drive_letters=drive_letters)
    p = Path(local_path)
    candidates: List[MatchCandidate] = []
    try:
        wb = CalamineWorkbook.from_path(str(p))
        for s_name in wb.sheet_names:
            data = wb.get_sheet_by_name(s_name).to_python()
            if not data or len(data) < 2:
                continue
            header_idx, col_map = _detect_rsch_sheet_header(data)
            if header_idx is None:
                continue
            for r_idx in range(header_idx + 1, len(data)):
                cand = _extract_rsch_candidate(data[r_idx], col_map, s_name, r_idx, start_d, end_d)
                if cand:
                    candidates.append(cand)
    except Exception as exc:
        logger.warning("Error reading RSCH file %s: %s", rsch_path, exc)
        record_loss(source=str(rsch_path), kind="reconciliation_rsch_read_error", reason=str(exc))
    finally:
        if tmp_cleanup and os.path.exists(tmp_cleanup):
            try:
                os.remove(tmp_cleanup)
            except OSError:
                logger.debug("Could not remove temp RSCH copy %s", tmp_cleanup, exc_info=True)
    return candidates


def _detect_master_sheet_header(data: List[List[Any]]) -> tuple[Optional[int], Dict[str, int]]:
    return _detect_sheet_header(
        data, ("заказчик", "клиент", "проект"), ("приход", "расход"), _MASTER_HEADER_RULES
    )


def _extract_master_candidate(
    raw_row: List[Any],
    col_map: Dict[str, int],
    curator_name: str,
    s_name: str,
    r_idx: int,
) -> Optional[MatchCandidate]:
    if not raw_row or not any(raw_row):
        return None
    inc = parse_decimal(_get_cell(raw_row, col_map, "income"), quantize_cents=True, default_zero=True)
    exp = parse_decimal(_get_cell(raw_row, col_map, "expense"), quantize_cents=True, default_zero=True)
    amt = inc if inc != Decimal("0.00") else -abs(exp)

    cust = str(_get_cell(raw_row, col_map, "customer") or "").strip()
    exec_name = str(_get_cell(raw_row, col_map, "executor") or "").strip()
    src_val = str(_get_cell(raw_row, col_map, "source") or "").strip()

    ident = cust or exec_name
    return MatchCandidate(
        id=f"master_{curator_name}_{s_name}_{r_idx}",
        identifier=ident,
        amount=amt,
        original_record=raw_row,
        extra_info={
            "customer": cust,
            "executor": exec_name,
            "curator": curator_name,
            "source": src_val,
            "sheet": s_name,
        },
    )


def collect_master_candidates_from_file(
    master_path: Path,
    curator_name: str,
    drive_letters: tuple[str, ...] = ("Q", "Z"),
) -> List[MatchCandidate]:
    local_path, tmp_cleanup = get_local_copy(str(master_path), drive_letters=drive_letters)
    p = Path(local_path)
    candidates: List[MatchCandidate] = []
    try:
        wb = CalamineWorkbook.from_path(str(p))
        for s_name in wb.sheet_names:
            data = wb.get_sheet_by_name(s_name).to_python()
            if not data or len(data) < 2:
                continue
            header_idx, col_map = _detect_master_sheet_header(data)
            if header_idx is None:
                continue
            for r_idx in range(header_idx + 1, len(data)):
                cand = _extract_master_candidate(data[r_idx], col_map, curator_name, s_name, r_idx)
                if cand:
                    candidates.append(cand)
    except Exception as exc:
        logger.warning("Error reading Master file %s: %s", master_path, exc)
        record_loss(
            source=str(master_path), kind="reconciliation_master_read_error", reason=str(exc)
        )
    finally:
        if tmp_cleanup and os.path.exists(tmp_cleanup):
            try:
                os.remove(tmp_cleanup)
            except OSError:
                logger.debug("Could not remove temp Master copy %s", tmp_cleanup, exc_info=True)
    return candidates


def build_reconciliation_sheet_spec(
    sheet_name: str,
    summary: CascadeMatchSummary,
    tolerance: Decimal,
) -> tuple[ReportSheetSpec, int, int, int]:
    matched_count = summary.matched_exact + summary.matched_alias + summary.matched_fuzzy
    unmapped_count = summary.unmapped + len(summary.unmatched_secondary)
    discrepancies = 0

    sheet_rows: List[List[Any]] = []
    for item in summary.matches:
        m_cand = item.primary
        m_cust = m_cand.extra_info.get("customer", m_cand.identifier)
        m_exec = m_cand.extra_info.get("executor", "")
        m_amt = m_cand.amount

        if item.status in ("exact", "alias", "fuzzy") and item.matched is not None:
            r_cand = item.matched
            r_cust = r_cand.extra_info.get("customer", r_cand.identifier)
            r_contr = r_cand.extra_info.get("contractor", "")
            r_amt = r_cand.amount
            r_acct = r_cand.extra_info.get("account", "")

            diff = abs(m_amt - r_amt)
            if diff > tolerance:
                status = "REVIEW"
                reason = f"Расхождение суммы (разница {diff})"
                discrepancies += 1
            else:
                status = "VERIFIED"
                if item.status == "exact":
                    reason = "Точное совпадение"
                elif item.status == "alias":
                    reason = "Совпадение по алиасу"
                else:
                    reason = f"Нечеткое совпадение ({item.score * 100:.0f}%)"

            sheet_rows.append(
                [
                    status,
                    reason,
                    m_cust,
                    m_exec,
                    float(m_amt),
                    r_cust,
                    r_contr,
                    float(r_amt),
                    float(diff),
                    r_acct,
                ]
            )
        else:
            # Master item unmapped in RSCH
            discrepancies += 1
            sheet_rows.append(
                [
                    "REVIEW",
                    "Не найдено в выписке РСЧ",
                    m_cust,
                    m_exec,
                    float(m_amt),
                    "",
                    "",
                    0.0,
                    float(abs(m_amt)),
                    "",
                ]
            )

    # Unmatched RSCH candidates
    for sec in summary.unmatched_secondary:
        discrepancies += 1
        r_cust = sec.extra_info.get("customer", sec.identifier)
        r_contr = sec.extra_info.get("contractor", "")
        r_amt = sec.amount
        r_acct = sec.extra_info.get("account", "")
        sheet_rows.append(
            [
                "REVIEW",
                "Не найдено в отчете куратора",
                "",
                "",
                0.0,
                r_cust,
                r_contr,
                float(r_amt),
                float(abs(r_amt)),
                r_acct,
            ]
        )

    spec = ReportSheetSpec(
        name=sheet_name,
        headers=list(RECONCILIATION_HEADERS),
        rows=sheet_rows,
        total_columns=[4, 7, 8],
    )
    return spec, matched_count, discrepancies, unmapped_count
