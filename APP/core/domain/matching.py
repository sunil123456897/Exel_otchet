"""Unified 4-Tier Matching Cascade Engine for transaction attribution.

Attributes transactions across standard bank reconciliation and universal
table mapping through a calibrated four-tier cascade:
1. Tier 1: Exact Match (canonical identifier + exact amount).
2. Tier 2: Alias Match (customer alias lookup + exact amount).
3. Tier 3: Fuzzy Match (Token-Sort Ratio >= 0.85 & Bigram Jaccard >= 0.80 within monetary tolerance).
4. Tier 4: Unmapped Fallback with structured reason and DataLossAudit logging.
"""

from __future__ import annotations

import difflib
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import (
    Callable,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    runtime_checkable,
)

from core.domain.data_loss_log import record_loss
from core.domain.normalization import (
    normalize_canonical_text,
    normalize_token_stream,
    parse_decimal,
)

logger = logging.getLogger(__name__)

_LEGAL_FORMS: frozenset[str] = frozenset(
    {
        "ооо",
        "ooo",
        "зао",
        "zao",
        "оао",
        "oao",
        "пао",
        "pao",
        "ип",
        "ip",
        "ао",
        "ao",
        "нао",
        "llc",
        "ltd",
    }
)


@runtime_checkable
class AliasRepositoryProtocol(Protocol):
    """Protocol for customer alias repositories."""

    def is_alias(self, master_customer: str, rsch_customer: str) -> bool: ...


AliasResolverType = Callable[[str], Sequence[str]] | AliasRepositoryProtocol


@dataclass(frozen=True)
class MatchCandidate:
    """Canonical representation of a transaction record candidate for matching."""

    id: object
    identifier: str
    amount: Decimal
    original_record: object = None
    extra_info: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            object.__setattr__(self, "amount", parse_decimal(self.amount))
        if not isinstance(self.identifier, str):
            object.__setattr__(self, "identifier", str(self.identifier or ""))
        if self.extra_info is None:
            object.__setattr__(self, "extra_info", {})


@dataclass(frozen=True)
class MatchResultItem:
    """Individual item resolution result within the matching cascade."""

    status: str  # 'exact' | 'alias' | 'fuzzy' | 'unmapped'
    primary: MatchCandidate
    matched: Optional[MatchCandidate]
    score: float
    discrepancy: Decimal
    reason: str


@dataclass(frozen=True)
class MatchingOptions:
    """Configuration options controlling cascade thresholds and behavior."""

    tolerance: Decimal = Decimal("0.00")
    fuzzy_threshold: float = 0.85
    bigram_threshold: float = 0.80
    allow_partial_name: bool = True
    audit_unmapped: bool = True
    allow_id_match: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.tolerance, Decimal):
            object.__setattr__(self, "tolerance", parse_decimal(self.tolerance))
        if self.fuzzy_threshold > 1.0:
            object.__setattr__(self, "fuzzy_threshold", self.fuzzy_threshold / 100.0)
        if self.bigram_threshold > 1.0:
            object.__setattr__(self, "bigram_threshold", self.bigram_threshold / 100.0)


@dataclass(frozen=True)
class CascadeMatchSummary:
    """Consolidated summary of matching cascade execution."""

    total_primary: int
    matched_exact: int
    matched_alias: int
    matched_fuzzy: int
    unmapped: int
    match_rate: float
    matches: Sequence[MatchResultItem]
    unmatched_secondary: Sequence[MatchCandidate] = ()

    @property
    def total_matched(self) -> int:
        return self.matched_exact + self.matched_alias + self.matched_fuzzy

    @property
    def match_rate_percent(self) -> float:
        return round(self.match_rate * 100.0, 2) if self.match_rate <= 1.0 else self.match_rate


CascadeMatchResult = CascadeMatchSummary


def _substantive_tokens(tokens: Sequence[str]) -> list[str]:
    """Filter tokens removing legal entity prefixes and 1-char symbols."""
    return [t for t in tokens if t.lower() not in _LEGAL_FORMS and len(t) > 1]


def _token_sort_ratio(s1: str, s2: str) -> float:
    """Calculate token sort ratio between two strings using normalized tokens."""
    tokens1 = sorted(normalize_token_stream(s1))
    tokens2 = sorted(normalize_token_stream(s2))
    if not tokens1 or not tokens2:
        return 0.0
    str1 = " ".join(tokens1)
    str2 = " ".join(tokens2)
    if str1 == str2:
        return 1.0
    return difflib.SequenceMatcher(None, str1, str2).ratio()


def _bigram_jaccard(s1: str, s2: str) -> float:
    """Calculate character-level bigram Jaccard similarity on canonical strings."""
    c1 = normalize_canonical_text(s1).replace(" ", "")
    c2 = normalize_canonical_text(s2).replace(" ", "")
    if not c1 or not c2:
        return 0.0
    if c1 == c2:
        return 1.0
    if len(c1) < 2 or len(c2) < 2:
        return 0.0
    b1 = {c1[i : i + 2] for i in range(len(c1) - 1)}
    b2 = {c2[i : i + 2] for i in range(len(c2) - 1)}
    union = b1 | b2
    return len(b1 & b2) / len(union)


def _partial_name_match(s1: str, s2: str) -> float:
    """Evaluate partial name match via containment or token subset."""
    c1 = normalize_canonical_text(s1).replace(" ", "")
    c2 = normalize_canonical_text(s2).replace(" ", "")
    if len(c1) >= 4 and len(c2) >= 4 and (c1 in c2 or c2 in c1):
        return 0.85
    tokens1 = set(_substantive_tokens(normalize_token_stream(s1)))
    tokens2 = set(_substantive_tokens(normalize_token_stream(s2)))
    if tokens1 and tokens2 and (tokens1.issubset(tokens2) or tokens2.issubset(tokens1)):
        return 0.85
    return 0.0


def _is_exact_identifier_match(a: MatchCandidate, b: MatchCandidate, allow_id_match: bool) -> bool:
    """Determine if two candidates match exactly by ID or canonical name."""
    if allow_id_match and a.id is not None and b.id is not None:
        str_a_id = str(a.id).strip()
        str_b_id = str(b.id).strip()
        if str_a_id and str_b_id and str_a_id.lower() == str_b_id.lower():
            return True

    tokens_a = normalize_token_stream(a.identifier)
    tokens_b = normalize_token_stream(b.identifier)
    sub_a = _substantive_tokens(tokens_a)
    sub_b = _substantive_tokens(tokens_b)
    if not sub_a or not sub_b:
        return False

    canon_a = normalize_canonical_text(a.identifier)
    canon_b = normalize_canonical_text(b.identifier)
    if canon_a and canon_a == canon_b:
        return True

    sorted_a = " ".join(sorted(tokens_a))
    sorted_b = " ".join(sorted(tokens_b))
    if sorted_a == sorted_b:
        return True

    sub_sorted_a = " ".join(sorted(sub_a))
    sub_sorted_b = " ".join(sorted(sub_b))
    return sub_sorted_a == sub_sorted_b


class MatchingCascadeEngine:
    """Unified 4-Tier Matching Cascade Engine for transaction counterparty resolution."""

    def __init__(
        self,
        alias_resolver: Optional[AliasResolverType] = None,
    ) -> None:
        self._alias_resolver = alias_resolver

    @staticmethod
    def _matches_callable_alias(
        resolver: Callable[[str], Sequence[str]], source: str, target: str
    ) -> bool:
        aliases = resolver(source)
        if not aliases:
            return False
        norm_target = normalize_canonical_text(target)
        return any(normalize_canonical_text(al) == norm_target for al in aliases)

    def _is_alias_match(self, a: MatchCandidate, b: MatchCandidate) -> bool:
        """Check if candidate a and candidate b are declared aliases."""
        if not self._alias_resolver:
            return False

        if isinstance(self._alias_resolver, AliasRepositoryProtocol):
            try:
                if self._alias_resolver.is_alias(a.identifier, b.identifier):
                    return True
            except Exception:
                logging.debug("Alias repository lookup failed", exc_info=True)

        if callable(self._alias_resolver):
            try:
                return self._matches_callable_alias(
                    self._alias_resolver, a.identifier, b.identifier
                ) or self._matches_callable_alias(
                    self._alias_resolver, b.identifier, a.identifier
                )
            except Exception:
                logging.debug("Callable alias lookup failed", exc_info=True)

        return False

    def _compute_fuzzy_score(
        self, p: MatchCandidate, c: MatchCandidate, opts: MatchingOptions
    ) -> float:
        """Score candidate similarity using Token-Sort Ratio and Bigram Jaccard."""
        sub_p = _substantive_tokens(normalize_token_stream(p.identifier))
        sub_c = _substantive_tokens(normalize_token_stream(c.identifier))
        if not sub_p or not sub_c:
            return 0.0

        tsr = _token_sort_ratio(p.identifier, c.identifier)
        bj = _bigram_jaccard(p.identifier, c.identifier)
        score = max(tsr, bj)
        if opts.allow_partial_name:
            pnr = _partial_name_match(p.identifier, c.identifier)
            score = max(score, pnr)

        passes = (
            tsr >= opts.fuzzy_threshold
            or bj >= opts.bigram_threshold
            or (
                opts.allow_partial_name
                and score >= min(opts.fuzzy_threshold, opts.bigram_threshold)
            )
        )
        return score if passes else 0.0

    @staticmethod
    def _determine_unmapped_reason(
        p: MatchCandidate,
        source_b: Sequence[MatchCandidate],
        opts: MatchingOptions,
    ) -> str:
        """Provide a structured diagnostic explanation for an unmapped candidate."""
        tokens = normalize_token_stream(p.identifier)
        if not tokens or not _substantive_tokens(tokens):
            return "empty_or_non_substantive_identifier"
        if not source_b:
            return "no_candidates_in_target"

        has_amount_match = any(abs(p.amount - b.amount) <= opts.tolerance for b in source_b)
        if not has_amount_match:
            return "no_amount_match_within_tolerance"

        return "below_fuzzy_threshold"

    def _match_tier1_exact(
        self,
        source_a: Sequence[MatchCandidate],
        source_b: Sequence[MatchCandidate],
        claimed_b: set[int],
        results: dict[int, MatchResultItem],
        opts: MatchingOptions,
    ) -> None:
        for idx_a, cand_a in enumerate(source_a):
            for idx_b, cand_b in enumerate(source_b):
                if idx_b in claimed_b:
                    continue
                if abs(cand_a.amount - cand_b.amount) == Decimal("0.00"):
                    if _is_exact_identifier_match(cand_a, cand_b, opts.allow_id_match):
                        claimed_b.add(idx_b)
                        results[idx_a] = MatchResultItem(
                            status="exact",
                            primary=cand_a,
                            matched=cand_b,
                            score=1.0,
                            discrepancy=Decimal("0.00"),
                            reason="exact_normalized_match",
                        )
                        break

    def _match_tier2_alias(
        self,
        source_a: Sequence[MatchCandidate],
        source_b: Sequence[MatchCandidate],
        claimed_b: set[int],
        results: dict[int, MatchResultItem],
    ) -> None:
        for idx_a, cand_a in enumerate(source_a):
            if idx_a in results:
                continue
            for idx_b, cand_b in enumerate(source_b):
                if idx_b in claimed_b:
                    continue
                if abs(cand_a.amount - cand_b.amount) == Decimal("0.00") and self._is_alias_match(
                    cand_a, cand_b
                ):
                    claimed_b.add(idx_b)
                    results[idx_a] = MatchResultItem(
                        status="alias",
                        primary=cand_a,
                        matched=cand_b,
                        score=1.0,
                        discrepancy=Decimal("0.00"),
                        reason="customer_alias_match",
                    )
                    break

    def _match_tier3_fuzzy(
        self,
        source_a: Sequence[MatchCandidate],
        source_b: Sequence[MatchCandidate],
        claimed_b: set[int],
        results: dict[int, MatchResultItem],
        opts: MatchingOptions,
    ) -> None:
        fuzzy_candidates: list[tuple[float, int, int, Decimal]] = []
        for idx_a, cand_a in enumerate(source_a):
            if idx_a in results:
                continue
            for idx_b, cand_b in enumerate(source_b):
                if idx_b in claimed_b:
                    continue
                disc = abs(cand_a.amount - cand_b.amount)
                if disc <= opts.tolerance:
                    score = self._compute_fuzzy_score(cand_a, cand_b, opts)
                    if score > 0.0:
                        fuzzy_candidates.append((score, idx_a, idx_b, disc))

        fuzzy_candidates.sort(key=lambda x: (-x[0], x[3]))
        for score, idx_a, idx_b, _disc in fuzzy_candidates:
            if idx_a in results or idx_b in claimed_b:
                continue
            claimed_b.add(idx_b)
            cand_a = source_a[idx_a]
            cand_b = source_b[idx_b]
            results[idx_a] = MatchResultItem(
                status="fuzzy",
                primary=cand_a,
                matched=cand_b,
                score=round(score, 4),
                discrepancy=cand_a.amount - cand_b.amount,
                reason=f"fuzzy_match_{int(score * 100)}pct",
            )

    def _match_tier4_unmapped(
        self,
        source_a: Sequence[MatchCandidate],
        source_b: Sequence[MatchCandidate],
        results: dict[int, MatchResultItem],
        opts: MatchingOptions,
    ) -> None:
        for idx_a, cand_a in enumerate(source_a):
            if idx_a in results:
                continue
            reason = self._determine_unmapped_reason(cand_a, source_b, opts)
            if opts.audit_unmapped:
                try:
                    record_loss(
                        source="MatchingCascadeEngine",
                        kind="unmapped_transaction",
                        reason=reason,
                        original_value=cand_a.identifier or str(cand_a.id),
                    )
                except Exception:
                    logger.debug("Failed to record data loss audit", exc_info=True)
            results[idx_a] = MatchResultItem(
                status="unmapped",
                primary=cand_a,
                matched=None,
                score=0.0,
                discrepancy=cand_a.amount,
                reason=reason,
            )

    def match(
        self,
        source_a: Sequence[MatchCandidate],
        source_b: Sequence[MatchCandidate],
        options: Optional[MatchingOptions] = None,
    ) -> CascadeMatchSummary:
        """Execute the 4-tier cascade matching process."""
        opts = options or MatchingOptions()
        total_primary = len(source_a)
        claimed_b: set[int] = set()
        results: dict[int, MatchResultItem] = {}

        self._match_tier1_exact(source_a, source_b, claimed_b, results, opts)
        self._match_tier2_alias(source_a, source_b, claimed_b, results)
        self._match_tier3_fuzzy(source_a, source_b, claimed_b, results, opts)
        self._match_tier4_unmapped(source_a, source_b, results, opts)

        ordered_matches = [results[i] for i in range(total_primary)]
        matched_exact = sum(1 for m in ordered_matches if m.status == "exact")
        matched_alias = sum(1 for m in ordered_matches if m.status == "alias")
        matched_fuzzy = sum(1 for m in ordered_matches if m.status == "fuzzy")
        unmapped = sum(1 for m in ordered_matches if m.status == "unmapped")
        total_matched = matched_exact + matched_alias + matched_fuzzy
        match_rate = round(float(total_matched / total_primary), 4) if total_primary > 0 else 0.0

        unmatched_secondary = [b for idx, b in enumerate(source_b) if idx not in claimed_b]

        return CascadeMatchSummary(
            total_primary=total_primary,
            matched_exact=matched_exact,
            matched_alias=matched_alias,
            matched_fuzzy=matched_fuzzy,
            unmapped=unmapped,
            match_rate=match_rate,
            matches=ordered_matches,
            unmatched_secondary=unmatched_secondary,
        )


__all__ = [
    "AliasRepositoryProtocol",
    "AliasResolverType",
    "CascadeMatchResult",
    "CascadeMatchSummary",
    "MatchCandidate",
    "MatchingCascadeEngine",
    "MatchingOptions",
    "MatchResultItem",
]
