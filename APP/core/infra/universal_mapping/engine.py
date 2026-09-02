"""Движок сверки: сопоставление строк двух таблиц и расчёт итогов.

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Dict, List, Optional

from core.domain.matching import (
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)
from core.domain.utils_helpers import to_decimal
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.universal_mapping.model import (
    ReconciliationMatch,
    UniversalComparisonResult,
    UniversalRow,
    _normalize_token,
    _string_similarity,
)


def _build_hash_indices_for_b(
    rows_b: List[UniversalRow],
) -> tuple[Dict[str, List[int]], Dict[str, List[int]]]:
    """Build fast O(1) hash indices for ID and normalized Name."""
    id_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    norm_name_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    for idx_b, r_b in enumerate(rows_b):
        if r_b.id_val:
            id_to_b_idx[r_b.id_val.lower()].append(idx_b)
        norm_b = _normalize_token(r_b.name_val)
        if norm_b:
            norm_name_to_b_idx[norm_b].append(idx_b)
    return id_to_b_idx, norm_name_to_b_idx


def _find_exact_match(
    r_a: UniversalRow,
    rows_b: List[UniversalRow],
    id_to_b_idx: Dict[str, List[int]],
    norm_name_to_b_idx: Dict[str, List[int]],
    used_b_indices: set[int],
    tol_dec: Decimal,
) -> Optional[int]:
    """Match row_a with row_b using exact ID or exact normalized name + amount."""
    # 1. Fast lookup by ID
    if r_a.id_val:
        for idx_b in id_to_b_idx.get(r_a.id_val.lower(), []):
            if idx_b not in used_b_indices:
                if abs(r_a.amount_val - rows_b[idx_b].amount_val) <= tol_dec:
                    return idx_b

    # 2. Fast lookup by Normalized Name
    norm_a = _normalize_token(r_a.name_val)
    if norm_a:
        for idx_b in norm_name_to_b_idx.get(norm_a, []):
            if idx_b not in used_b_indices:
                if abs(r_a.amount_val - rows_b[idx_b].amount_val) <= tol_dec:
                    return idx_b

    return None


def _find_fuzzy_match(
    r_a: UniversalRow,
    rows_b: List[UniversalRow],
    used_b_indices: set[int],
    tol_dec: Decimal,
    alias_repo: Optional[CustomerAliasRepository],
) -> tuple[Optional[int], float]:
    """Find best fuzzy name match within amount tolerance."""
    best_b_idx: Optional[int] = None
    best_score = 0.0

    for idx_b, r_b in enumerate(rows_b):
        if idx_b in used_b_indices:
            continue
        if abs(r_a.amount_val - r_b.amount_val) > tol_dec:
            continue

        is_alias = bool(
            alias_repo
            and r_a.name_val
            and r_b.name_val
            and alias_repo.is_alias(r_a.name_val, r_b.name_val)
        )
        sim = 1.0 if is_alias else _string_similarity(r_a.name_val, r_b.name_val)

        if (is_alias or sim >= 0.75) and sim > best_score:
            best_score = sim
            best_b_idx = idx_b

    return best_b_idx, best_score


def _find_discrepancy_match(
    r_a: UniversalRow,
    id_to_b_idx: Dict[str, List[int]],
    norm_name_to_b_idx: Dict[str, List[int]],
    used_b_indices: set[int],
) -> Optional[int]:
    """Find row_b matching ID or Name but having amount difference."""
    if r_a.id_val:
        for idx_b in id_to_b_idx.get(r_a.id_val.lower(), []):
            if idx_b not in used_b_indices:
                return idx_b

    norm_a = _normalize_token(r_a.name_val)
    if norm_a:
        for idx_b in norm_name_to_b_idx.get(norm_a, []):
            if idx_b not in used_b_indices:
                return idx_b

    return None


def universal_rows_to_candidates(
    rows: List[UniversalRow], prefix: str = "row"
) -> List[MatchCandidate]:
    """Convert UniversalRow objects to MatchCandidates for MatchingCascadeEngine."""
    return [
        MatchCandidate(
            id=r.id_val if r.id_val else f"{prefix}_{idx}",
            identifier=r.name_val,
            amount=r.amount_val,
            original_record=r,
            extra_info={"raw_index": r.raw_index, "id_val": r.id_val, "idx": idx},
        )
        for idx, r in enumerate(rows)
    ]


def run_universal_reconciliation(
    rows_a: List[UniversalRow],
    rows_b: List[UniversalRow],
    file_a_name: str = "Файл А",
    file_b_name: str = "Файл Б",
    tolerance: str | float | Decimal = Decimal("0.00"),
    alias_repo: Optional[CustomerAliasRepository] = None,
) -> UniversalComparisonResult:
    """Execute high-speed multi-strategy reconciliation leveraging MatchingCascadeEngine."""
    tol_dec = to_decimal(tolerance)
    total_amt_a = sum((r.amount_val for r in rows_a), Decimal("0.00"))
    total_amt_b = sum((r.amount_val for r in rows_b), Decimal("0.00"))

    result = UniversalComparisonResult(
        file_a_name=file_a_name,
        file_b_name=file_b_name,
        total_rows_a=len(rows_a),
        total_rows_b=len(rows_b),
        total_amount_a=total_amt_a,
        total_amount_b=total_amt_b,
    )

    candidates_a = universal_rows_to_candidates(rows_a, prefix="a")
    candidates_b = universal_rows_to_candidates(rows_b, prefix="b")

    engine = MatchingCascadeEngine(alias_resolver=alias_repo)
    cascade_opts = MatchingOptions(
        tolerance=tol_dec,
        fuzzy_threshold=0.75,
        bigram_threshold=0.75,
        allow_partial_name=True,
        audit_unmapped=False,
        allow_id_match=True,
    )
    summary = engine.match(candidates_a, candidates_b, options=cascade_opts)

    matches: List[ReconciliationMatch] = []
    unmatched_a_rows: List[UniversalRow] = []

    for item in summary.matches:
        r_a = item.primary.original_record
        assert isinstance(r_a, UniversalRow)
        if item.status == "exact" and item.matched is not None:
            r_b = item.matched.original_record
            assert isinstance(r_b, UniversalRow)
            matches.append(
                ReconciliationMatch(
                    status="EXACT",
                    score=100.0,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=item.discrepancy,
                    comment="Полное совпадение суммы и идентификатора/названия",
                )
            )
            result.matched_exact_count += 1
        elif item.status in ("alias", "fuzzy") and item.matched is not None:
            r_b = item.matched.original_record
            assert isinstance(r_b, UniversalRow)
            score_pct = round(item.score * 100.0, 1)
            matches.append(
                ReconciliationMatch(
                    status="FUZZY_NAME",
                    score=score_pct,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=item.discrepancy,
                    comment=f"Сумма совпала, неточное совпадение имени ({int(score_pct)}%)",
                )
            )
            result.matched_fuzzy_count += 1
        else:
            unmatched_a_rows.append(r_a)

    unmatched_b_rows: List[UniversalRow] = [
        cand.original_record
        for cand in summary.unmatched_secondary
        if isinstance(cand.original_record, UniversalRow)
    ]

    # Discrepancy pass on remaining unmapped candidates
    id_to_b_idx, norm_name_to_b_idx = _build_hash_indices_for_b(unmatched_b_rows)
    used_unmatched_b: set[int] = set()

    for r_a in unmatched_a_rows:
        best_b = _find_discrepancy_match(r_a, id_to_b_idx, norm_name_to_b_idx, used_unmatched_b)
        if best_b is not None:
            used_unmatched_b.add(best_b)
            r_b = unmatched_b_rows[best_b]
            delta = r_a.amount_val - r_b.amount_val
            matches.append(
                ReconciliationMatch(
                    status="AMOUNT_DIFF",
                    score=50.0,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=delta,
                    comment=f"Контрагент совпал, расхождение суммы: {delta:+,.2f} ₽",
                )
            )
            result.amount_diff_count += 1
        else:
            matches.append(
                ReconciliationMatch(
                    status="ONLY_IN_A",
                    score=0.0,
                    row_a=r_a,
                    row_b=None,
                    delta_amount=r_a.amount_val,
                    comment=f"Запись найдена только в {file_a_name}",
                )
            )
            result.only_in_a_count += 1

    for idx_b, r_b in enumerate(unmatched_b_rows):
        if idx_b not in used_unmatched_b:
            matches.append(
                ReconciliationMatch(
                    status="ONLY_IN_B",
                    score=0.0,
                    row_a=None,
                    row_b=r_b,
                    delta_amount=-r_b.amount_val,
                    comment=f"Запись найдена только в {file_b_name}",
                )
            )
            result.only_in_b_count += 1

    result.matches = matches
    return result
