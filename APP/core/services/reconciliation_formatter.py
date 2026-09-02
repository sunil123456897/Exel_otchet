"""Formatting and candidate collection helpers for ReconciliationEngine."""

from __future__ import annotations

import datetime
import logging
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


def collect_rsch_candidates_from_file(
    rsch_path: Path,
    start_d: Optional[datetime.date] = None,
    end_d: Optional[datetime.date] = None,
) -> List[MatchCandidate]:
    local_path, _ = get_local_copy(str(rsch_path), drive_letters=("Q", "Z"))
    p = Path(local_path)
    candidates: List[MatchCandidate] = []
    try:
        wb = CalamineWorkbook.from_path(str(p))
        for s_name in wb.sheet_names:
            data = wb.get_sheet_by_name(s_name).to_python()
            if not data or len(data) < 2:
                continue
            header_idx = None
            for r in range(min(len(data), 30)):
                row_norm = [normalize_text(c) for c in data[r] if c is not None]
                if any("дата" in c or "число" in c for c in row_norm) and any(
                    "приход" in c or "расход" in c for c in row_norm
                ):
                    header_idx = r
                    break
            if header_idx is None:
                continue

            headers = [normalize_text(c) for c in data[header_idx]]
            col_map: Dict[str, int] = {}
            for idx, h in enumerate(headers):
                if not h:
                    continue
                if "дата" in h or "число" in h:
                    col_map.setdefault("date", idx)
                elif "клиент" in h or "заказчик" in h or "проект" in h:
                    col_map.setdefault("customer", idx)
                elif "контрагент" in h:
                    col_map.setdefault("contractor", idx)
                elif "приход" in h:
                    col_map.setdefault("income", idx)
                elif "расход" in h:
                    col_map.setdefault("expense", idx)
                elif "исполнитель" in h or "куратор" in h:
                    col_map.setdefault("executor", idx)
                elif "коммент" in h:
                    col_map.setdefault("comment", idx)
                elif "р/с" in h or "счет" in h:
                    col_map.setdefault("account", idx)

            for r_idx in range(header_idx + 1, len(data)):
                raw_row = data[r_idx]
                if not raw_row or not any(raw_row):
                    continue
                d_val = raw_row[col_map["date"]] if "date" in col_map else None
                d_obj = parse_date_soft(d_val)
                if start_d and end_d and d_obj:
                    if not (start_d <= d_obj <= end_d):
                        continue

                inc = (
                    parse_decimal(
                        raw_row[col_map["income"]], quantize_cents=True, default_zero=True
                    )
                    if "income" in col_map
                    else Decimal("0.00")
                )
                exp = (
                    parse_decimal(
                        raw_row[col_map["expense"]], quantize_cents=True, default_zero=True
                    )
                    if "expense" in col_map
                    else Decimal("0.00")
                )
                amt = inc if inc != Decimal("0.00") else -abs(exp)

                cust = (
                    str(raw_row[col_map["customer"]] or "").strip() if "customer" in col_map else ""
                )
                contr = (
                    str(raw_row[col_map["contractor"]] or "").strip()
                    if "contractor" in col_map
                    else ""
                )
                exec_name = (
                    str(raw_row[col_map["executor"]] or "").strip() if "executor" in col_map else ""
                )
                acct = (
                    str(raw_row[col_map["account"]] or "").strip() if "account" in col_map else ""
                )
                comm = (
                    str(raw_row[col_map["comment"]] or "").strip() if "comment" in col_map else ""
                )

                ident = cust or contr or exec_name
                candidates.append(
                    MatchCandidate(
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
                )
    except Exception as exc:
        logger.warning("Error reading RSCH file %s: %s", rsch_path, exc)
        record_loss(
            source=str(rsch_path),
            kind="reconciliation_rsch_read_error",
            reason=str(exc),
        )
    return candidates


def collect_master_candidates_from_file(
    master_path: Path,
    curator_name: str,
) -> List[MatchCandidate]:
    local_path, _ = get_local_copy(str(master_path), drive_letters=("Q", "Z"))
    p = Path(local_path)
    candidates: List[MatchCandidate] = []
    try:
        wb = CalamineWorkbook.from_path(str(p))
        for s_name in wb.sheet_names:
            data = wb.get_sheet_by_name(s_name).to_python()
            if not data or len(data) < 2:
                continue
            header_idx = None
            for r in range(min(len(data), 30)):
                row_norm = [normalize_text(c) for c in data[r] if c is not None]
                if any("заказчик" in c or "клиент" in c or "проект" in c for c in row_norm) and any(
                    "приход" in c or "расход" in c for c in row_norm
                ):
                    header_idx = r
                    break
            if header_idx is None:
                continue

            headers = [normalize_text(c) for c in data[header_idx]]
            col_map: Dict[str, int] = {}
            for idx, h in enumerate(headers):
                if not h:
                    continue
                if "клиент" in h or "заказчик" in h or "проект" in h:
                    col_map.setdefault("customer", idx)
                elif "исполнитель" in h or "сотрудник" in h:
                    col_map.setdefault("executor", idx)
                elif "приход" in h:
                    col_map.setdefault("income", idx)
                elif "расход" in h:
                    col_map.setdefault("expense", idx)
                elif "источник" in h:
                    col_map.setdefault("source", idx)

            for r_idx in range(header_idx + 1, len(data)):
                raw_row = data[r_idx]
                if not raw_row or not any(raw_row):
                    continue
                inc = (
                    parse_decimal(
                        raw_row[col_map["income"]], quantize_cents=True, default_zero=True
                    )
                    if "income" in col_map
                    else Decimal("0.00")
                )
                exp = (
                    parse_decimal(
                        raw_row[col_map["expense"]], quantize_cents=True, default_zero=True
                    )
                    if "expense" in col_map
                    else Decimal("0.00")
                )
                amt = inc if inc != Decimal("0.00") else -abs(exp)

                cust = (
                    str(raw_row[col_map["customer"]] or "").strip() if "customer" in col_map else ""
                )
                exec_name = (
                    str(raw_row[col_map["executor"]] or "").strip() if "executor" in col_map else ""
                )
                src_val = (
                    str(raw_row[col_map["source"]] or "").strip() if "source" in col_map else ""
                )

                ident = cust or exec_name
                candidates.append(
                    MatchCandidate(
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
                )
    except Exception as exc:
        logger.warning("Error reading Master file %s: %s", master_path, exc)
        record_loss(
            source=str(master_path),
            kind="reconciliation_master_read_error",
            reason=str(exc),
        )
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
        total_columns=[5, 8, 9],
    )
    return spec, matched_count, discrepancies, unmapped_count
