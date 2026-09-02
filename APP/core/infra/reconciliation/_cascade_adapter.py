"""Adapter bridging bank reconciliation data structures with MatchingCascadeEngine."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional, Sequence

from core.domain.matching import (
    AliasResolverType,
    CascadeMatchSummary,
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)
from ._types import MasterReconciliationRow, RschReconciliationRow


def master_rows_to_candidates(
    rows: Sequence[MasterReconciliationRow],
) -> list[MatchCandidate]:
    """Convert MasterReconciliationRows into MatchCandidates."""
    candidates: list[MatchCandidate] = []
    for idx, r in enumerate(rows):
        amount = r.income if r.income != Decimal("0.00") else -abs(r.expense)
        candidates.append(
            MatchCandidate(
                id=f"master_{r.row_index}_{idx}",
                identifier=r.customer or r.executor,
                amount=amount,
                original_record=r,
                extra_info={
                    "row_index": r.row_index,
                    "executor": r.executor,
                    "customer": r.customer,
                    "income": r.income,
                    "expense": r.expense,
                },
            )
        )
    return candidates


def rsch_rows_to_candidates(
    rows: Sequence[RschReconciliationRow],
) -> list[MatchCandidate]:
    """Convert RschReconciliationRows into MatchCandidates."""
    candidates: list[MatchCandidate] = []
    for idx, r in enumerate(rows):
        amount = r.income if r.income != Decimal("0.00") else -abs(r.expense)
        candidates.append(
            MatchCandidate(
                id=r.row_id or f"rsch_{r.row_index}_{idx}",
                identifier=r.customer or r.contractor or r.executor,
                amount=amount,
                original_record=r,
                extra_info={
                    "row_index": r.row_index,
                    "executor": r.executor,
                    "customer": r.customer,
                    "contractor": r.contractor,
                    "comment": r.comment,
                    "income": r.income,
                    "expense": r.expense,
                },
            )
        )
    return candidates


def reconcile_rows_via_cascade(
    master_rows: Sequence[MasterReconciliationRow],
    rsch_rows: Sequence[RschReconciliationRow],
    alias_repo: Optional[AliasResolverType] = None,
    options: Optional[MatchingOptions] = None,
) -> CascadeMatchSummary:
    """Run cascade reconciliation for master and rsch rows."""
    source_a = master_rows_to_candidates(master_rows)
    source_b = rsch_rows_to_candidates(rsch_rows)
    engine = MatchingCascadeEngine(alias_resolver=alias_repo)
    return engine.match(source_a, source_b, options=options)


__all__ = [
    "master_rows_to_candidates",
    "rsch_rows_to_candidates",
    "reconcile_rows_via_cascade",
]
