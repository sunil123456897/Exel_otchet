"""3-Tier Matching Cascade & Data Loss Audit Reconciliation Pipeline (Ticket 04)."""

from __future__ import annotations

import difflib
import enum
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from core.domain.amount_soft import to_decimal_soft
from core.domain.matching import (
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)
from core.domain.utils_helpers import normalize_text
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.event_queue import WorkerEventQueue, PipelineProgressEvent

logger = logging.getLogger("ReconciliationPipeline")


class ReconciliationMatchStatus(str, enum.Enum):
    EXACT = "EXACT"
    ALIAS = "ALIAS"
    FUZZY = "FUZZY"
    UNMAPPED = "UNMAPPED"


@dataclass
class ReconciliationItem:
    rsch_id: Any
    rsch_customer: str
    rsch_amount: Decimal
    status: ReconciliationMatchStatus
    matched_customer: Optional[str] = None
    matched_curator: Optional[str] = None
    score: float = 0.0
    discrepancy_amount: Decimal = Decimal("0.00")
    details: str = ""


@dataclass
class ReconciliationResult:
    total_count: int = 0
    matched_count: int = 0
    unmapped_count: int = 0
    items: List[ReconciliationItem] = field(default_factory=list)
    audit_entries: List[Dict[str, Any]] = field(default_factory=list)


def _token_sort_ratio(text_a: str, text_b: str) -> float:
    tokens_a = " ".join(sorted(normalize_text(text_a).split()))
    tokens_b = " ".join(sorted(normalize_text(text_b).split()))
    if not tokens_a or not tokens_b:
        return 0.0
    if tokens_a == tokens_b:
        return 100.0
    return difflib.SequenceMatcher(None, tokens_a, tokens_b).ratio() * 100.0


class ReconciliationPipeline:
    """Orchestrates 3-tier cascade matching: Exact -> Alias -> Fuzzy (>=85%)."""

    def __init__(
        self,
        alias_repo: Optional[CustomerAliasRepository] = None,
        event_queue: Optional[WorkerEventQueue] = None,
        fuzzy_threshold: float = 85.0,
    ) -> None:
        self.alias_repo = alias_repo
        self.event_queue = event_queue
        self.fuzzy_threshold = fuzzy_threshold

    def match_entries(
        self,
        master_records: List[Dict[str, Any]],
        rsch_entries: List[Dict[str, Any]],
    ) -> ReconciliationResult:
        total = len(rsch_entries)
        items: List[ReconciliationItem] = []
        audit_entries: List[Dict[str, Any]] = []
        matched_count = 0
        unmapped_count = 0

        # Convert rsch_entries (primary) to MatchCandidates
        candidates_rsch: List[MatchCandidate] = []
        for idx, entry in enumerate(rsch_entries):
            raw_cust = str(entry.get("customer", "") or "").strip()
            amt = entry.get("amount", Decimal("0.00"))
            if not isinstance(amt, Decimal):
                amt = to_decimal_soft(
                    amt,
                    error_label="Reconciliation Amount",
                    source="RSCH",
                    kind="reconciliation",
                    reason="invalid_amount",
                )
            candidates_rsch.append(
                MatchCandidate(
                    id=entry.get("id", idx),
                    identifier=raw_cust,
                    amount=amt,
                    original_record=entry,
                    extra_info={"idx": idx, "entry": entry},
                )
            )

        # Convert master_records (target) to MatchCandidates
        candidates_master: List[MatchCandidate] = []
        for idx, m in enumerate(master_records):
            raw_cust = str(m.get("customer", "") or "").strip()
            amt = m.get("amount", Decimal("0.00"))
            if not isinstance(amt, Decimal):
                amt = to_decimal_soft(
                    amt,
                    error_label="Reconciliation Amount",
                    source="Master",
                    kind="reconciliation",
                    reason="invalid_amount",
                )
            candidates_master.append(
                MatchCandidate(
                    id=m.get("id", idx),
                    identifier=raw_cust,
                    amount=amt,
                    original_record=m,
                    extra_info={"idx": idx, "master": m},
                )
            )

        f_thresh = (
            self.fuzzy_threshold / 100.0 if self.fuzzy_threshold > 1.0 else self.fuzzy_threshold
        )
        opts = MatchingOptions(
            tolerance=Decimal("0.00"),
            fuzzy_threshold=f_thresh,
            bigram_threshold=0.80,
            allow_partial_name=True,
            audit_unmapped=True,
            allow_id_match=False,
        )

        engine = MatchingCascadeEngine(alias_resolver=self.alias_repo)
        cascade_summary = engine.match(candidates_rsch, candidates_master, options=opts)

        for idx, res_item in enumerate(cascade_summary.matches):
            raw_customer = res_item.primary.identifier
            rsch_id = res_item.primary.id
            rsch_amt = res_item.primary.amount

            if res_item.status == "exact" and res_item.matched is not None:
                matched_record = res_item.matched.original_record
                matched_cust = (
                    matched_record.get("customer")
                    if isinstance(matched_record, dict)
                    else res_item.matched.identifier
                )
                matched_curator = (
                    matched_record.get("curator") if isinstance(matched_record, dict) else None
                )
                item = ReconciliationItem(
                    rsch_id=rsch_id,
                    rsch_customer=raw_customer,
                    rsch_amount=rsch_amt,
                    status=ReconciliationMatchStatus.EXACT,
                    matched_customer=matched_cust,
                    matched_curator=matched_curator,
                    score=100.0,
                    details="Exact normalized match",
                )
                matched_count += 1
            elif res_item.status == "alias" and res_item.matched is not None:
                matched_record = res_item.matched.original_record
                matched_cust = (
                    matched_record.get("customer")
                    if isinstance(matched_record, dict)
                    else res_item.matched.identifier
                )
                matched_curator = (
                    matched_record.get("curator") if isinstance(matched_record, dict) else None
                )
                item = ReconciliationItem(
                    rsch_id=rsch_id,
                    rsch_customer=raw_customer,
                    rsch_amount=rsch_amt,
                    status=ReconciliationMatchStatus.ALIAS,
                    matched_customer=matched_cust,
                    matched_curator=matched_curator,
                    score=100.0,
                    details="Matched via Customer Alias dictionary",
                )
                matched_count += 1
            elif res_item.status == "fuzzy" and res_item.matched is not None:
                matched_record = res_item.matched.original_record
                matched_cust = (
                    matched_record.get("customer")
                    if isinstance(matched_record, dict)
                    else res_item.matched.identifier
                )
                matched_curator = (
                    matched_record.get("curator") if isinstance(matched_record, dict) else None
                )
                score_val = res_item.score * 100.0
                item = ReconciliationItem(
                    rsch_id=rsch_id,
                    rsch_customer=raw_customer,
                    rsch_amount=rsch_amt,
                    status=ReconciliationMatchStatus.FUZZY,
                    matched_customer=matched_cust,
                    matched_curator=matched_curator,
                    score=score_val,
                    details=f"Fuzzy token sort match ({score_val:.1f}%)",
                )
                matched_count += 1
            else:
                unmapped_count += 1
                audit_record = {
                    "rsch_id": rsch_id,
                    "customer": raw_customer,
                    "amount": str(rsch_amt),
                    "reason": "unmapped_entity_below_threshold",
                }
                audit_entries.append(audit_record)
                item = ReconciliationItem(
                    rsch_id=rsch_id,
                    rsch_customer=raw_customer,
                    rsch_amount=rsch_amt,
                    status=ReconciliationMatchStatus.UNMAPPED,
                    matched_customer=None,
                    matched_curator=None,
                    score=0.0,
                    details=(
                        "No match found above threshold" if raw_customer else "Empty customer name"
                    ),
                )

            items.append(item)

            if self.event_queue and (idx % 10 == 0 or idx == total - 1):
                pct = (idx + 1) / max(1, total)
                self.event_queue.publish(
                    PipelineProgressEvent(
                        percentage=pct,
                        message=f"Сверка записей {idx + 1}/{total}",
                        step=idx + 1,
                        total_steps=total,
                    )
                )

        return ReconciliationResult(
            total_count=total,
            matched_count=matched_count,
            unmapped_count=unmapped_count,
            items=items,
            audit_entries=audit_entries,
        )

    def _match_single_entry(
        self,
        entry_id: Any,
        raw_customer: str,
        norm_customer: str,
        rsch_amt: Decimal,
        master_map: Dict[str, Dict[str, Any]],
        alias_map: Dict[str, Tuple[str, Optional[str]]],
    ) -> ReconciliationItem:
        if not norm_customer:
            return ReconciliationItem(
                rsch_id=entry_id,
                rsch_customer=raw_customer,
                rsch_amount=rsch_amt,
                status=ReconciliationMatchStatus.UNMAPPED,
                details="Empty customer name",
            )

        # ── Tier 1: Exact Normalized Match ────────────────────────────
        if norm_customer in master_map:
            m = master_map[norm_customer]
            return ReconciliationItem(
                rsch_id=entry_id,
                rsch_customer=raw_customer,
                rsch_amount=rsch_amt,
                status=ReconciliationMatchStatus.EXACT,
                matched_customer=m.get("customer"),
                matched_curator=m.get("curator"),
                score=100.0,
                details="Exact normalized match",
            )

        # ── Tier 2: Customer Alias Match ──────────────────────────────
        if norm_customer in alias_map:
            canonical_name, curator = alias_map[norm_customer]
            return ReconciliationItem(
                rsch_id=entry_id,
                rsch_customer=raw_customer,
                rsch_amount=rsch_amt,
                status=ReconciliationMatchStatus.ALIAS,
                matched_customer=canonical_name,
                matched_curator=curator,
                score=100.0,
                details="Matched via Customer Alias dictionary",
            )

        # ── Tier 3: Fuzzy Token Sort Match (>= 85%) ───────────────────
        best_score = 0.0
        best_match = None
        for m_norm, m_record in master_map.items():
            score = _token_sort_ratio(norm_customer, m_norm)
            if score > best_score:
                best_score = score
                best_match = m_record

        if best_match and best_score >= self.fuzzy_threshold:
            return ReconciliationItem(
                rsch_id=entry_id,
                rsch_customer=raw_customer,
                rsch_amount=rsch_amt,
                status=ReconciliationMatchStatus.FUZZY,
                matched_customer=best_match.get("customer"),
                matched_curator=best_match.get("curator"),
                score=best_score,
                details=f"Fuzzy token sort match ({best_score:.1f}%)",
            )

        # ── Below Threshold: Unmapped ─────────────────────────────────
        return ReconciliationItem(
            rsch_id=entry_id,
            rsch_customer=raw_customer,
            rsch_amount=rsch_amt,
            status=ReconciliationMatchStatus.UNMAPPED,
            matched_customer=None,
            matched_curator=None,
            score=best_score,
            details="No match found above threshold",
        )
