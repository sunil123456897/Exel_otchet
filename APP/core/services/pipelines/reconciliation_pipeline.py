"""3-Tier Matching Cascade & Data Loss Audit Reconciliation Pipeline (Ticket 04)."""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional

from core.domain.amount_soft import to_decimal_soft
from core.domain.matching import (
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)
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


from core.services.reconciliation_engine import ReconciliationEngine


_STATUS_MAP: dict[str, ReconciliationMatchStatus] = {
    "exact": ReconciliationMatchStatus.EXACT,
    "alias": ReconciliationMatchStatus.ALIAS,
    "fuzzy": ReconciliationMatchStatus.FUZZY,
}


def _records_to_candidates(
    records: List[Dict[str, Any]], *, source_label: str, payload_key: str
) -> List[MatchCandidate]:
    candidates: List[MatchCandidate] = []
    for idx, entry in enumerate(records):
        raw_cust = str(entry.get("customer", "") or "").strip()
        amt = entry.get("amount", Decimal("0.00"))
        if not isinstance(amt, Decimal):
            amt = to_decimal_soft(
                amt,
                error_label="Reconciliation Amount",
                source=source_label,
                kind="reconciliation",
                reason="invalid_amount",
            )
        candidates.append(
            MatchCandidate(
                id=entry.get("id", idx),
                identifier=raw_cust,
                amount=amt,
                original_record=entry,
                extra_info={"idx": idx, payload_key: entry},
            )
        )
    return candidates


def _to_reconciliation_item(
    res_item: Any, audit_entries: List[Dict[str, Any]]
) -> tuple[ReconciliationItem, bool]:
    raw_customer = res_item.primary.identifier
    rsch_id = res_item.primary.id
    rsch_amt = res_item.primary.amount
    matched_status = _STATUS_MAP.get(res_item.status)
    if matched_status is not None and res_item.matched is not None:
        rec = res_item.matched.original_record
        matched_cust = rec.get("customer") if isinstance(rec, dict) else res_item.matched.identifier
        matched_curator = rec.get("curator") if isinstance(rec, dict) else None
        if matched_status == ReconciliationMatchStatus.FUZZY:
            score_val = res_item.score * 100.0
            details = f"Fuzzy token sort match ({score_val:.1f}%)"
        elif matched_status == ReconciliationMatchStatus.ALIAS:
            score_val = 100.0
            details = "Matched via Customer Alias dictionary"
        else:
            score_val = 100.0
            details = "Exact normalized match"
        return (
            ReconciliationItem(
                rsch_id=rsch_id,
                rsch_customer=raw_customer,
                rsch_amount=rsch_amt,
                status=matched_status,
                matched_customer=matched_cust,
                matched_curator=matched_curator,
                score=score_val,
                details=details,
            ),
            True,
        )

    audit_entries.append(
        {
            "rsch_id": rsch_id,
            "customer": raw_customer,
            "amount": str(rsch_amt),
            "reason": "unmapped_entity_below_threshold",
        }
    )
    return (
        ReconciliationItem(
            rsch_id=rsch_id,
            rsch_customer=raw_customer,
            rsch_amount=rsch_amt,
            status=ReconciliationMatchStatus.UNMAPPED,
            score=0.0,
            details="No match found above threshold" if raw_customer else "Empty customer name",
        ),
        False,
    )


class ReconciliationPipeline:
    """Orchestrates 3-tier cascade matching: Exact -> Alias -> Fuzzy (>=85%)."""

    def __init__(
        self,
        alias_repo: Optional[CustomerAliasRepository] = None,
        event_queue: Optional[WorkerEventQueue] = None,
        fuzzy_threshold: float = 85.0,
        engine: Optional[ReconciliationEngine] = None,
    ) -> None:
        self.alias_repo = alias_repo
        self.event_queue = event_queue
        self.fuzzy_threshold = fuzzy_threshold
        self.engine = engine or ReconciliationEngine(
            alias_resolver=alias_repo,
            event_queue=event_queue,
        )

    def match_entries(
        self,
        master_records: List[Dict[str, Any]],
        rsch_entries: List[Dict[str, Any]],
    ) -> ReconciliationResult:
        """Run 3-tier matching cascade between RSCH entries and master records."""
        total = len(rsch_entries)
        candidates_rsch = _records_to_candidates(rsch_entries, source_label="RSCH", payload_key="entry")
        candidates_master = _records_to_candidates(
            master_records, source_label="Master", payload_key="master"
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
        cascade_summary = MatchingCascadeEngine(alias_resolver=self.alias_repo).match(
            candidates_rsch, candidates_master, options=opts
        )

        items: List[ReconciliationItem] = []
        audit_entries: List[Dict[str, Any]] = []
        matched_count = 0
        unmapped_count = 0
        for idx, res_item in enumerate(cascade_summary.matches):
            item, is_matched = _to_reconciliation_item(res_item, audit_entries)
            items.append(item)
            if is_matched:
                matched_count += 1
            else:
                unmapped_count += 1
            self._maybe_emit_progress(idx, total)

        return ReconciliationResult(
            total_count=total,
            matched_count=matched_count,
            unmapped_count=unmapped_count,
            items=items,
            audit_entries=audit_entries,
        )

    def _maybe_emit_progress(self, idx: int, total: int) -> None:
        if self.event_queue and (idx % 10 == 0 or idx == total - 1):
            self.event_queue.publish(
                PipelineProgressEvent(
                    percentage=(idx + 1) / max(1, total),
                    message=f"Сверка записей {idx + 1}/{total}",
                    step=idx + 1,
                    total_steps=total,
                )
            )
