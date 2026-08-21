"""Движок сверки: сопоставление строк двух таблиц и расчёт итогов.

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Dict, List, Optional


from core.domain.utils_helpers import to_decimal
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.universal_mapping.model import (
    ReconciliationMatch,
    UniversalComparisonResult,
    UniversalRow,
    _normalize_token,
    _string_similarity,
)

def run_universal_reconciliation(
    rows_a: List[UniversalRow],
    rows_b: List[UniversalRow],
    file_a_name: str = "Файл А",
    file_b_name: str = "Файл Б",
    tolerance: str | float | Decimal = Decimal("0.00"),
    alias_repo: Optional[CustomerAliasRepository] = None,
) -> UniversalComparisonResult:
    """Execute high-speed multi-strategy reconciliation with hash indexing."""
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

    used_b_indices = set()
    matches: List[ReconciliationMatch] = []

    # Build Hash Index for Rows B (O(1) lookups)
    id_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    norm_name_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    for idx_b, r_b in enumerate(rows_b):
        if r_b.id_val:
            id_to_b_idx[r_b.id_val.lower()].append(idx_b)
        norm_b = _normalize_token(r_b.name_val)
        if norm_b:
            norm_name_to_b_idx[norm_b].append(idx_b)

    # 1. Exact Match Strategy: Exact (ID + Amount) or Exact (Normalized Name + Amount)
    for r_a in rows_a:
        best_b_idx: Optional[int] = None

        # 1A. Fast lookup by ID
        if r_a.id_val:
            cand_indices = id_to_b_idx.get(r_a.id_val.lower(), [])
            for idx_b in cand_indices:
                if idx_b not in used_b_indices:
                    r_b = rows_b[idx_b]
                    if abs(r_a.amount_val - r_b.amount_val) <= tol_dec:
                        best_b_idx = idx_b
                        break

        # 1B. Fast lookup by Normalized Name
        if best_b_idx is None:
            norm_a = _normalize_token(r_a.name_val)
            if norm_a:
                cand_indices = norm_name_to_b_idx.get(norm_a, [])
                for idx_b in cand_indices:
                    if idx_b not in used_b_indices:
                        r_b = rows_b[idx_b]
                        if abs(r_a.amount_val - r_b.amount_val) <= tol_dec:
                            best_b_idx = idx_b
                            break

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
            matches.append(
                ReconciliationMatch(
                    status="EXACT",
                    score=100.0,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=r_a.amount_val - r_b.amount_val,
                    comment="Полное совпадение суммы и идентификатора/названия",
                )
            )
            result.matched_exact_count += 1

    # 2. Fuzzy Match Strategy: Alias match or String similarity >= 0.75 + Amount Match
    for r_a in rows_a:
        if any(m.row_a is r_a for m in matches):
            continue

        best_b_idx = None
        best_score = 0.0

        for idx_b, r_b in enumerate(rows_b):
            if idx_b in used_b_indices:
                continue

            amt_diff = abs(r_a.amount_val - r_b.amount_val)
            if amt_diff > tol_dec:
                continue

            is_alias = False
            if alias_repo and r_a.name_val and r_b.name_val:
                is_alias = alias_repo.is_alias(r_a.name_val, r_b.name_val)

            sim = _string_similarity(r_a.name_val, r_b.name_val) if not is_alias else 1.0

            if (is_alias or sim >= 0.75) and sim > best_score:
                best_score = sim
                best_b_idx = idx_b

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
            matches.append(
                ReconciliationMatch(
                    status="FUZZY_NAME",
                    score=round(best_score * 100.0, 1),
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=r_a.amount_val - r_b.amount_val,
                    comment=f"Сумма совпала, неточное совпадение имени ({int(best_score * 100)}%)",
                )
            )
            result.matched_fuzzy_count += 1

    # 3. Discrepancy Matching: Same ID or Name, but differing amount
    for r_a in rows_a:
        if any(m.row_a is r_a for m in matches):
            continue

        best_b_idx = None
        norm_a = _normalize_token(r_a.name_val)

        # Lookup by ID
        if r_a.id_val:
            for idx_b in id_to_b_idx.get(r_a.id_val.lower(), []):
                if idx_b not in used_b_indices:
                    best_b_idx = idx_b
                    break

        # Lookup by Name
        if best_b_idx is None and norm_a:
            for idx_b in norm_name_to_b_idx.get(norm_a, []):
                if idx_b not in used_b_indices:
                    best_b_idx = idx_b
                    break

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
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

    # 4. Items present only in File A
    for r_a in rows_a:
        if not any(m.row_a is r_a for m in matches):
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

    # 5. Items present only in File B
    for idx_b, r_b in enumerate(rows_b):
        if idx_b not in used_b_indices:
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
