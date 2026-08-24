"""3-Tier Matching Cascade & Data Loss Audit Reconciliation Pipeline (Ticket 04)."""

from __future__ import annotations

import difflib
import enum
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from core.domain.amount_soft import to_decimal_soft
from core.domain.data_loss_log import record_loss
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
    # Fast substring containment bonus
    if len(tokens_a) >= 4 and len(tokens_b) >= 4 and (tokens_a in tokens_b or tokens_b in tokens_a):
        ratio = difflib.SequenceMatcher(None, tokens_a, tokens_b).ratio() * 100.0
        return max(ratio, 88.0)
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

        # Build normalized lookup for Master records
        # Map: norm_customer -> master_record
        master_map: Dict[str, Dict[str, Any]] = {}
        for m in master_records:
            c_name = m.get("customer", "")
            norm = normalize_text(c_name)
            if norm:
                master_map[norm] = m

        # Preload aliases if repo available
        alias_map: Dict[str, Tuple[str, Optional[str]]] = {}
        if self.alias_repo:
            try:
                all_aliases = self.alias_repo.get_all_aliases()
                for a in all_aliases:
                    rsch_cust = getattr(a, "rsch_customer", None) or (
                        a.get("alias") if isinstance(a, dict) else ""
                    )
                    master_cust = getattr(a, "master_customer", None) or (
                        a.get("canonical_name") if isinstance(a, dict) else ""
                    )
                    alias_norm = normalize_text(rsch_cust)
                    if alias_norm:
                        alias_map[alias_norm] = (master_cust, None)
            except Exception as e:
                logger.warning("Could not preload aliases: %s", e)

        for idx, entry in enumerate(rsch_entries):
            raw_customer = str(entry.get("customer", "") or "").strip()
            norm_customer = normalize_text(raw_customer)
            rsch_amt = entry.get("amount", Decimal("0.00"))
            if not isinstance(rsch_amt, Decimal):
                rsch_amt = to_decimal_soft(
                    rsch_amt,
                    error_label="Reconciliation Amount",
                    source="RSCH",
                    kind="reconciliation",
                    reason="invalid_amount",
                )

            item = self._match_single_entry(
                entry_id=entry.get("id", idx),
                raw_customer=raw_customer,
                norm_customer=norm_customer,
                rsch_amt=rsch_amt,
                master_map=master_map,
                alias_map=alias_map,
            )

            if item.status != ReconciliationMatchStatus.UNMAPPED:
                matched_count += 1
            else:
                unmapped_count += 1
                audit_record = {
                    "rsch_id": item.rsch_id,
                    "customer": raw_customer,
                    "amount": str(rsch_amt),
                    "reason": "unmapped_entity_below_threshold",
                }
                audit_entries.append(audit_record)
                record_loss(
                    source="Reconciliation",
                    kind="unmapped_customer",
                    reason="below_fuzzy_threshold",
                    original_value=raw_customer,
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
