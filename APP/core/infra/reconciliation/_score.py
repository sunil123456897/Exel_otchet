from __future__ import annotations

import logging
from collections import Counter, defaultdict
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any, Optional

from ._resolve import _executor_matches, _row_amount_matches
from ._types import MasterReconciliationRow, ReconciliationRow, RschReconciliationRow
from ._utils import (
    REASON_AMOUNT_MISMATCH,
    REASON_CUSTOMER_MISMATCH,
    REASON_EXECUTOR_MISMATCH,
    REASON_NO_CURATOR,
    REASON_NO_RSCH,
    STATUS_ERROR,
    STATUS_REVIEW,
    STATUS_VERIFIED,
    _canonical_match_text,
    _compact_text,
    _executor_alias_keys,
    _normalize_text,
    _text_tokens,
)

_log = logging.getLogger(__name__)


def _token_substring_match(
    master_tokens: set[str],
    cand_tokens: set[str],
) -> bool:
    """Check if any token from one set is a substring of any token in the other (>=3 chars)."""
    if not master_tokens or not cand_tokens:
        return False
    for mt in master_tokens:
        if len(mt) < 3:
            continue
        for ct in cand_tokens:
            if len(ct) < 3:
                continue
            if mt in ct or ct in mt:
                return True
    return False


def _jaccard_similarity(left_tokens: set[str], right_tokens: set[str]) -> float:
    """Jaccard coefficient on two token sets."""
    if not left_tokens or not right_tokens:
        return 0.0
    intersection = left_tokens & right_tokens
    union = left_tokens | right_tokens
    return len(intersection) / len(union)


def _score_executor(master_executor: str, rsch_executor: str) -> float:
    if _executor_matches(master_executor, rsch_executor):
        return 50.0
    if master_executor and rsch_executor:
        left_keys = _executor_alias_keys(master_executor)
        right_keys = _executor_alias_keys(rsch_executor)
        if left_keys & right_keys:
            return 30.0
    return 0.0


_SUBSTRING_MIN_LEN = 6


def _has_alias_candidate(alias_repo: Optional[Any], master_customer: str, candidate: str) -> bool:
    if alias_repo is None or getattr(alias_repo, "is_alias", None) is None:
        return False
    try:
        return bool(alias_repo.is_alias(master_customer, candidate))
    except Exception:
        _log.debug("Alias check failed for %r vs %r", master_customer, candidate, exc_info=True)
        return False


def _score_by_token_overlap(
    master_tokens: set[str], cand_tokens: set[str], master_norm: str, cand_norm: str
) -> float:
    if _token_substring_match(master_tokens, cand_tokens):
        return 38.0
    if master_tokens and cand_tokens:
        master_text = " ".join(master_tokens)
        if any(len(ct) >= 4 and ct in master_text for ct in cand_tokens):
            return 35.0
    j = _jaccard_similarity(master_tokens, cand_tokens)
    if j >= 0.3:
        return 35.0 * j
    if master_norm and cand_norm:
        r = SequenceMatcher(None, master_norm, cand_norm).ratio()
        if r >= 0.6:
            return 30.0 * r
    return 0.0


def _score_single_candidate(
    candidate: str,
    master_customer: str,
    master_norm: str,
    master_canon: str,
    master_tokens: set[str],
    alias_repo: Optional[Any],
) -> float:
    if not candidate:
        return 0.0
    if _has_alias_candidate(alias_repo, master_customer, candidate):
        return 50.0

    cand_norm = _normalize_text(candidate)
    cand_canon = _canonical_match_text(candidate)
    if master_canon and master_canon == cand_canon:
        return 50.0
    if master_norm and cand_norm and (master_norm in cand_norm or cand_norm in master_norm):
        return 45.0

    mast_comp = _compact_text(master_customer)
    cand_comp = _compact_text(candidate)
    if (
        len(mast_comp) >= _SUBSTRING_MIN_LEN
        and len(cand_comp) >= _SUBSTRING_MIN_LEN
        and (mast_comp in cand_comp or cand_comp in mast_comp)
    ):
        return 40.0

    return _score_by_token_overlap(master_tokens, _text_tokens(candidate), master_norm, cand_norm)


def _score_customer(
    master_customer: str,
    rsch: RschReconciliationRow,
    alias_repo: Optional[Any] = None,
) -> float:
    master_norm = _normalize_text(master_customer)
    master_canon = _canonical_match_text(master_customer)
    master_tokens = _text_tokens(master_customer)

    best_score = 0.0
    for candidate in (rsch.customer, rsch.contractor, rsch.comment):
        if not candidate:
            continue
        s = _score_single_candidate(
            candidate, master_customer, master_norm, master_canon, master_tokens, alias_repo
        )
        if s > best_score:
            best_score = s
            if best_score >= 50.0:
                break
    return best_score


def _score_pair(
    master: MasterReconciliationRow,
    rsch: RschReconciliationRow,
    same_row_bonus: bool = False,
    alias_repo: Optional[Any] = None,
) -> float:
    """Score how well an RSCH row matches a Master row (0..100+)."""
    if not _row_amount_matches(master, rsch):
        return -1.0

    score = 30.0 if same_row_bonus else 0.0
    score += _score_executor(master.executor, rsch.executor)
    score += _score_customer(master.customer, rsch, alias_repo=alias_repo)
    return score


def _is_customer_match(
    master_customer: str,
    rsch: RschReconciliationRow,
    alias_repo: Optional[Any] = None,
) -> bool:
    for candidate in (rsch.customer, rsch.contractor, rsch.comment):
        if not candidate:
            continue
        if _has_alias_candidate(alias_repo, master_customer, candidate):
            return True
        mc = _canonical_match_text(master_customer)
        cc = _canonical_match_text(candidate)
        if mc and mc == cc:
            return True
        mn = _normalize_text(master_customer)
        cn = _normalize_text(candidate)
        if mn and cn and (mn in cn or cn in mn):
            return True
    return False


def _pair_reason(
    master: MasterReconciliationRow,
    rsch: RschReconciliationRow,
    score: float,
    alias_repo: Optional[Any] = None,
) -> str:
    """Determine human-readable reason for a match pair."""
    if score >= 90:
        return ""
    if score < 0:
        return REASON_NO_RSCH

    executor_ok = _executor_matches(master.executor, rsch.executor)
    customer_ok = _is_customer_match(master.customer, rsch, alias_repo=alias_repo)

    if executor_ok and not customer_ok:
        return REASON_CUSTOMER_MISMATCH
    if customer_ok and not executor_ok:
        return REASON_EXECUTOR_MISMATCH
    if not executor_ok and not customer_ok:
        return REASON_CUSTOMER_MISMATCH
    return REASON_AMOUNT_MISMATCH


def _build_amount_index(
    rsch_rows: list[RschReconciliationRow],
) -> dict[Decimal, list[tuple[int, RschReconciliationRow]]]:
    amount_to_rsch: dict[Decimal, list[tuple[int, RschReconciliationRow]]] = defaultdict(list)
    for idx, row in enumerate(rsch_rows):
        if row.income != 0:
            amount_to_rsch[abs(row.income).quantize(Decimal("0.01"))].append((idx, row))
        if row.expense != 0:
            amount_to_rsch[abs(row.expense).quantize(Decimal("0.01"))].append((idx, row))
    return amount_to_rsch


def _get_target_amounts(row: MasterReconciliationRow) -> set[Decimal]:
    target_amounts: set[Decimal] = set()
    if row.income != 0:
        target_amounts.add(abs(row.income).quantize(Decimal("0.01")))
    if row.expense != 0:
        target_amounts.add(abs(row.expense).quantize(Decimal("0.01")))
    return target_amounts


def _find_best_candidate_for_master(
    mi: int,
    mrow: MasterReconciliationRow,
    amount_to_rsch: dict[Decimal, list[tuple[int, RschReconciliationRow]]],
    alias_repo: Optional[Any],
) -> tuple[int, int, float]:
    candidates: list[tuple[float, int]] = []
    for amt in _get_target_amounts(mrow):
        for ri, rrow in amount_to_rsch.get(amt, []):
            same_row = mrow.row_index > 0 and mrow.row_index == rrow.row_index
            s = _score_pair(mrow, rrow, same_row_bonus=same_row, alias_repo=alias_repo)
            if s >= 0:
                candidates.append((s, ri))

    if candidates:
        candidates.sort(key=lambda x: -x[0])
        best_score, best_ri = candidates[0]
        return (mi, best_ri, best_score)
    return (mi, -1, -1.0)


def _find_next_best_rsch(
    mrow: MasterReconciliationRow,
    rsch_rows: list[RschReconciliationRow],
    amount_to_rsch: dict[Decimal, list[tuple[int, RschReconciliationRow]]],
    used_rsch: set[int],
    alias_repo: Optional[Any],
) -> Optional[tuple[int, float]]:
    remaining: list[tuple[float, int]] = []
    for amt in _get_target_amounts(mrow):
        for ri2, _ in amount_to_rsch.get(amt, []):
            if ri2 in used_rsch:
                continue
            s = _score_pair(
                mrow,
                rsch_rows[ri2],
                same_row_bonus=(mrow.row_index > 0 and mrow.row_index == rsch_rows[ri2].row_index),
                alias_repo=alias_repo,
            )
            if s >= 0:
                remaining.append((s, ri2))
    if remaining:
        remaining.sort(key=lambda x: -x[0])
        return (remaining[0][1], remaining[0][0])
    return None


def _greedy_assign_pairs(
    master_rows: list[MasterReconciliationRow],
    rsch_rows: list[RschReconciliationRow],
    master_assignments: list[tuple[int, int, float]],
    amount_to_rsch: dict[Decimal, list[tuple[int, RschReconciliationRow]]],
    alias_repo: Optional[Any],
) -> tuple[dict[int, tuple[int, float]], set[int]]:
    master_assignments.sort(key=lambda x: -x[2])
    final_pairs: dict[int, tuple[int, float]] = {}
    used_rsch: set[int] = set()

    for mi, ri, score in master_assignments:
        if ri < 0:
            continue
        if ri in used_rsch:
            next_best = _find_next_best_rsch(
                master_rows[mi], rsch_rows, amount_to_rsch, used_rsch, alias_repo
            )
            if next_best is not None:
                final_pairs[mi] = next_best
                used_rsch.add(next_best[0])
        else:
            final_pairs[mi] = (ri, score)
            used_rsch.add(ri)

    return final_pairs, used_rsch


def _build_reconciliation_rows(
    master_rows: list[MasterReconciliationRow],
    rsch_rows: list[RschReconciliationRow],
    alias_repo: Optional[Any] = None,
) -> list[ReconciliationRow]:
    """Simplified scoring-based matching."""
    amount_to_rsch = _build_amount_index(rsch_rows)
    master_assignments = [
        _find_best_candidate_for_master(mi, mrow, amount_to_rsch, alias_repo)
        for mi, mrow in enumerate(master_rows)
    ]
    final_pairs, used_rsch = _greedy_assign_pairs(
        master_rows, rsch_rows, master_assignments, amount_to_rsch, alias_repo
    )

    result: list[ReconciliationRow] = []
    for mi, mrow in enumerate(master_rows):
        if mi in final_pairs:
            ri, score = final_pairs[mi]
            rrow = rsch_rows[ri]
            if score >= 90:
                status, reason = STATUS_VERIFIED, ""
            elif score >= 40:
                status = STATUS_REVIEW
                reason = _pair_reason(mrow, rrow, score)
            else:
                status = STATUS_ERROR
                reason = _pair_reason(mrow, rrow, score)
            result.append(ReconciliationRow(master=mrow, rsch=rrow, status=status, reason=reason))
        else:
            result.append(
                ReconciliationRow(master=mrow, rsch=None, status=STATUS_ERROR, reason=REASON_NO_RSCH)
            )

    for ri, rrow in enumerate(rsch_rows):
        if ri not in used_rsch:
            result.append(
                ReconciliationRow(master=None, rsch=rrow, status=STATUS_ERROR, reason=REASON_NO_CURATOR)
            )

    return result


def _cooccurrence_upgrade(rows: list[ReconciliationRow]) -> list[ReconciliationRow]:
    pair_counts: Counter[tuple[str, str]] = Counter()
    for row in rows:
        if row.status == STATUS_VERIFIED and row.master is not None and row.rsch is not None:
            m_exec = _canonical_match_text(row.master.executor)
            r_exec = _canonical_match_text(row.rsch.executor)
            if m_exec and r_exec:
                pair_counts[(m_exec, r_exec)] += 1

    trusted_pairs = {pair for pair, count in pair_counts.items() if count >= 3}
    if not trusted_pairs:
        return rows

    upgraded = 0
    new_rows: list[ReconciliationRow] = []
    for row in rows:
        if row.status == STATUS_REVIEW and row.master is not None and row.rsch is not None:
            m_exec = _canonical_match_text(row.master.executor)
            r_exec = _canonical_match_text(row.rsch.executor)
            if (m_exec, r_exec) in trusted_pairs:
                new_rows.append(
                    ReconciliationRow(
                        master=row.master,
                        rsch=row.rsch,
                        status=STATUS_VERIFIED,
                        reason="",
                    )
                )
                upgraded += 1
                continue
        new_rows.append(row)

    _log.info(
        "Co-occurrence: %d REVIEW -> VERIFIED (trusted pairs: %d, total pairs: %d)",
        upgraded,
        len(trusted_pairs),
        len(pair_counts),
    )
    return new_rows


def _suppress_rsch_rows_matched_by_excluded_master_filters(
    rsch_rows: list[RschReconciliationRow],
    excluded_master_rows: list[MasterReconciliationRow],
) -> list[RschReconciliationRow]:
    if not excluded_master_rows:
        return rsch_rows

    suppressed_indexes: set[int] = set()
    for master_row in excluded_master_rows:
        candidates = [
            (idx, row) for idx, row in enumerate(rsch_rows) if idx not in suppressed_indexes
        ]
        best_idx: int | None = None
        best_score = -1.0
        for idx, row in candidates:
            s = _score_pair(
                master_row,
                row,
                same_row_bonus=(master_row.row_index > 0 and master_row.row_index == row.row_index),
            )
            if s > best_score:
                best_score = s
                best_idx = idx
        if best_idx is not None:
            suppressed_indexes.add(best_idx)

    if not suppressed_indexes:
        return rsch_rows
    return [row for idx, row in enumerate(rsch_rows) if idx not in suppressed_indexes]
