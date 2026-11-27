"""Comprehensive unit tests for Unified 4-Tier Matching Cascade Engine (Ticket 02)."""

from decimal import Decimal
from typing import Sequence
import pytest

from core.domain.matching import (
    AliasRepositoryProtocol,
    CascadeMatchResult,
    CascadeMatchSummary,
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)


class DummyAliasRepo:
    """Mock alias repository implementing AliasRepositoryProtocol."""

    def __init__(self, alias_pairs: list[tuple[str, str]]) -> None:
        self.pairs = set(alias_pairs)

    def is_alias(self, master_customer: str, rsch_customer: str) -> bool:
        return (master_customer, rsch_customer) in self.pairs or (
            rsch_customer,
            master_customer,
        ) in self.pairs


def test_match_candidate_initialization_and_coercion() -> None:
    """Test MatchCandidate dataclass behavior, immutability, and amount coercion."""
    c1 = MatchCandidate(
        id=1,
        identifier="ООО Ромашка",
        amount=Decimal("15000.50"),
        original_record={"raw": "val"},
        extra_info={"source": "test"},
    )
    assert c1.id == 1
    assert c1.identifier == "ООО Ромашка"
    assert c1.amount == Decimal("15000.50")
    assert c1.original_record == {"raw": "val"}
    assert c1.extra_info["source"] == "test"

    # Coerce float / str amount
    c2 = MatchCandidate(id="2", identifier="ИП Иванов", amount="2500.75")  # type: ignore[arg-type]
    assert isinstance(c2.amount, Decimal)
    assert c2.amount == Decimal("2500.75")

    # Frozen immutability
    with pytest.raises(AttributeError):
        c1.identifier = "New Name"  # type: ignore[misc]


def test_matching_options_normalization() -> None:
    """Test MatchingOptions threshold normalization and defaults."""
    opts = MatchingOptions()
    assert opts.tolerance == Decimal("0.00")
    assert opts.fuzzy_threshold == 0.85
    assert opts.bigram_threshold == 0.80
    assert opts.allow_partial_name is True

    # Normalize percentage > 1.0
    opts_pct = MatchingOptions(
        tolerance="10.50",  # type: ignore[arg-type]
        fuzzy_threshold=85.0,
        bigram_threshold=80.0,
    )
    assert opts_pct.tolerance == Decimal("10.50")
    assert opts_pct.fuzzy_threshold == 0.85
    assert opts_pct.bigram_threshold == 0.80


def test_tier1_exact_normalized_match() -> None:
    """Tier 1: exact normalized canonical name and exact amount match."""
    engine = MatchingCascadeEngine()
    source_a = [
        MatchCandidate(id=1, identifier="ООО «Ромашка»", amount=Decimal("10000.00")),
        MatchCandidate(id=2, identifier="Вектор Торг ООО", amount=Decimal("5000.00")),
    ]
    source_b = [
        # Canonical punctuation & legal form variation
        MatchCandidate(id=101, identifier="ООО Ромашка", amount=Decimal("10000.00")),
        # Token word order variation: "ООО Торг Вектор" vs "Вектор Торг ООО"
        MatchCandidate(id=102, identifier="ООО Торг Вектор", amount=Decimal("5000.00")),
    ]

    summary = engine.match(source_a, source_b)
    assert summary.total_primary == 2
    assert summary.matched_exact == 2
    assert summary.matched_alias == 0
    assert summary.matched_fuzzy == 0
    assert summary.unmapped == 0
    assert summary.match_rate == 1.0
    assert summary.match_rate_percent == 100.0
    assert len(summary.unmatched_secondary) == 0

    assert summary.matches[0].status == "exact"
    assert summary.matches[0].matched is not None
    assert summary.matches[0].matched.id == 101
    assert summary.matches[0].score == 1.0
    assert summary.matches[0].discrepancy == Decimal("0.00")

    assert summary.matches[1].status == "exact"
    assert summary.matches[1].matched is not None
    assert summary.matches[1].matched.id == 102


def test_tier1_amount_mismatch_prevents_exact_match() -> None:
    """Tier 1 requires exact amount difference == 0."""
    engine = MatchingCascadeEngine()
    source_a = [
        MatchCandidate(id=1, identifier="ООО Ромашка", amount=Decimal("10000.00")),
    ]
    source_b = [
        # Same identifier, different amount
        MatchCandidate(id=101, identifier="ООО Ромашка", amount=Decimal("9999.00")),
    ]

    summary = engine.match(source_a, source_b)
    assert summary.matched_exact == 0
    assert summary.unmapped == 1
    assert summary.matches[0].status == "unmapped"


def test_substantive_tokens_guard_prevents_false_matches() -> None:
    """Empty or legal-form-only identifiers (e.g. 'ООО', 'ИП') must not match."""
    engine = MatchingCascadeEngine()
    source_a = [
        MatchCandidate(id=1, identifier="ООО", amount=Decimal("5000.00")),
        MatchCandidate(id=2, identifier="   ", amount=Decimal("3000.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="ИП", amount=Decimal("5000.00")),
        MatchCandidate(id=102, identifier="ООО", amount=Decimal("3000.00")),
    ]

    summary = engine.match(source_a, source_b)
    assert summary.matched_exact == 0
    assert summary.matched_fuzzy == 0
    assert summary.unmapped == 2


def test_tier1_id_matching() -> None:
    """Tier 1 matches on identical non-empty IDs when allow_id_match is True."""
    engine = MatchingCascadeEngine()
    source_a = [
        MatchCandidate(id="ORD-101", identifier="Старое название", amount=Decimal("12000.00")),
    ]
    source_b = [
        MatchCandidate(id="ORD-101", identifier="Новое название", amount=Decimal("12000.00")),
    ]

    # With allow_id_match=True
    summary_with_id = engine.match(source_a, source_b, options=MatchingOptions(allow_id_match=True))
    assert summary_with_id.matched_exact == 1
    assert summary_with_id.matches[0].status == "exact"

    # With allow_id_match=False
    summary_no_id = engine.match(source_a, source_b, options=MatchingOptions(allow_id_match=False))
    assert summary_no_id.matched_exact == 0


def test_tier2_alias_matching_with_callable() -> None:
    """Tier 2: counterparty alias resolution using a Callable resolver."""
    aliases = {
        "сбер": ["пао сбербанк", "сбербанк"],
        "пао сбербанк": ["сбер"],
    }

    def custom_alias_resolver(name: str) -> Sequence[str]:
        return aliases.get(name.lower(), [])

    engine = MatchingCascadeEngine(alias_resolver=custom_alias_resolver)
    source_a = [
        MatchCandidate(id=1, identifier="Сбер", amount=Decimal("75000.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="ПАО Сбербанк", amount=Decimal("75000.00")),
    ]

    summary = engine.match(source_a, source_b)
    assert summary.matched_exact == 0
    assert summary.matched_alias == 1
    assert summary.matches[0].status == "alias"
    assert summary.matches[0].matched is not None
    assert summary.matches[0].matched.id == 101
    assert summary.matches[0].score == 1.0


def test_tier2_alias_matching_with_repository_protocol() -> None:
    """Tier 2: alias resolution using an object implementing AliasRepositoryProtocol."""
    repo = DummyAliasRepo([("ООО Вектор Плюс", "Вектор")])
    assert isinstance(repo, AliasRepositoryProtocol)

    engine = MatchingCascadeEngine(alias_resolver=repo)
    source_a = [
        MatchCandidate(id=1, identifier="Вектор", amount=Decimal("25000.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="ООО Вектор Плюс", amount=Decimal("25000.00")),
    ]

    summary = engine.match(source_a, source_b)
    assert summary.matched_alias == 1
    assert summary.matches[0].status == "alias"
    assert summary.matches[0].matched is not None
    assert summary.matches[0].matched.id == 101


def test_tier3_fuzzy_matching_token_sort_and_bigram() -> None:
    """Tier 3: fuzzy matching evaluating Token-Sort and Bigram Jaccard within tolerance."""
    engine = MatchingCascadeEngine()
    source_a = [
        # Substring / partial name: "АО Северный Ветер Лтд" vs "АО Северный Ветер"
        MatchCandidate(id=1, identifier="АО Северный Ветер Лтд", amount=Decimal("50000.00")),
        # Slight typo / character variation
        MatchCandidate(id=2, identifier="ООО ПрогрессСтрой", amount=Decimal("30000.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="АО Северный Ветер", amount=Decimal("50000.00")),
        MatchCandidate(id=102, identifier="ООО ПрогресСтрой", amount=Decimal("30000.00")),
    ]

    summary = engine.match(
        source_a, source_b, options=MatchingOptions(fuzzy_threshold=0.85, bigram_threshold=0.80)
    )
    assert summary.matched_fuzzy == 2
    assert summary.matches[0].status == "fuzzy"
    assert summary.matches[0].matched is not None
    assert summary.matches[0].matched.id == 101
    assert summary.matches[0].score >= 0.85

    assert summary.matches[1].status == "fuzzy"
    assert summary.matches[1].matched is not None
    assert summary.matches[1].matched.id == 102
    assert summary.matches[1].score >= 0.85


def test_tier3_fuzzy_matching_monetary_tolerance() -> None:
    """Tier 3 supports monetary tolerance for rounding or fee differences."""
    engine = MatchingCascadeEngine()
    source_a = [
        MatchCandidate(id=1, identifier="ООО Альфа Консалт", amount=Decimal("10000.50")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="ООО Альфа Консалтинг", amount=Decimal("10000.00")),
    ]

    # Without tolerance (0.00) -> amount discrepancy exceeds tolerance -> unmapped
    summary_zero_tol = engine.match(
        source_a, source_b, options=MatchingOptions(tolerance=Decimal("0.00"))
    )
    assert summary_zero_tol.matched_fuzzy == 0
    assert summary_zero_tol.unmapped == 1

    # With tolerance (1.00) -> matches
    summary_tol = engine.match(
        source_a, source_b, options=MatchingOptions(tolerance=Decimal("1.00"))
    )
    assert summary_tol.matched_fuzzy == 1
    assert summary_tol.matches[0].discrepancy == Decimal("0.50")


def test_tier3_greedy_assignment_highest_similarity_wins() -> None:
    """When multiple primary candidates match a target, the highest score claims it."""
    engine = MatchingCascadeEngine()
    source_a = [
        # Candidate 1: poor match
        MatchCandidate(id=1, identifier="Интернейшнл Торг", amount=Decimal("1000.00")),
        # Candidate 2: almost exact match
        MatchCandidate(id=2, identifier="Интернейшнл Трейдинг Групп", amount=Decimal("1000.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="Интернейшнл Трейдинг Груп", amount=Decimal("1000.00")),
    ]

    summary = engine.match(source_a, source_b)
    # Candidate 2 should have claimed 101
    assert summary.matches[1].status == "fuzzy"
    assert summary.matches[1].matched is not None
    assert summary.matches[1].matched.id == 101

    # Candidate 1 should remain unmapped
    assert summary.matches[0].status == "unmapped"


def test_tier4_unmapped_reasons_and_data_loss_audit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tier 4: unmapped fallback produces structured reason and logs to record_loss."""
    recorded_losses: list[dict[str, object]] = []

    def mock_record_loss(**kwargs: object) -> None:
        recorded_losses.append(kwargs)

    monkeypatch.setattr("core.domain.matching.record_loss", mock_record_loss)

    engine = MatchingCascadeEngine()
    source_a = [
        # No matching amount
        MatchCandidate(id=1, identifier="Неизвестная Компания 1", amount=Decimal("999999.00")),
        # Empty identifier
        MatchCandidate(id=2, identifier="", amount=Decimal("100.00")),
        # Amount matches but name completely dissimilar
        MatchCandidate(id=3, identifier="Совершенно Другая Фирма", amount=Decimal("500.00")),
    ]
    source_b = [
        MatchCandidate(id=101, identifier="ООО Ромашка", amount=Decimal("500.00")),
    ]

    summary = engine.match(source_a, source_b, options=MatchingOptions(audit_unmapped=True))
    assert summary.unmapped == 3
    assert summary.match_rate == 0.0

    # Reason checks
    assert summary.matches[0].reason == "no_amount_match_within_tolerance"
    assert summary.matches[1].reason == "empty_or_non_substantive_identifier"
    assert summary.matches[2].reason == "below_fuzzy_threshold"

    # Audit logging checks
    assert len(recorded_losses) == 3
    assert recorded_losses[0]["reason"] == "no_amount_match_within_tolerance"
    assert recorded_losses[1]["reason"] == "empty_or_non_substantive_identifier"
    assert recorded_losses[2]["reason"] == "below_fuzzy_threshold"


def test_empty_sources() -> None:
    """Empty source_a and source_b handled gracefully."""
    engine = MatchingCascadeEngine()
    summary = engine.match([], [])
    assert summary.total_primary == 0
    assert summary.total_matched == 0
    assert summary.match_rate == 0.0
    assert len(summary.matches) == 0

    # Empty source_b
    cand = MatchCandidate(id=1, identifier="ООО Тест", amount=Decimal("100.00"))
    summary_empty_b = engine.match([cand], [])
    assert summary_empty_b.total_primary == 1
    assert summary_empty_b.unmapped == 1
    assert summary_empty_b.matches[0].reason == "no_candidates_in_target"


def test_cascade_match_result_alias() -> None:
    """Verify CascadeMatchResult is an alias of CascadeMatchSummary."""
    assert CascadeMatchResult is CascadeMatchSummary


def test_matching_cascade_edge_cases() -> None:
    """Verify internal helpers, exception resilience, and edge case branches."""
    # 1. Non-string identifier coercion and None extra_info
    c_none = MatchCandidate(id=1, identifier=None, amount=Decimal("10.00"), extra_info=None)  # type: ignore[arg-type]
    assert c_none.identifier == ""
    assert c_none.extra_info == {}

    # 2. match_rate_percent when match_rate is already percentage (> 1.0)
    summary_dummy = CascadeMatchSummary(
        total_primary=1,
        matched_exact=1,
        matched_alias=0,
        matched_fuzzy=0,
        unmapped=0,
        match_rate=100.0,
        matches=(),
    )
    assert summary_dummy.match_rate_percent == 100.0

    # 3. Helpers: _token_sort_ratio, _bigram_jaccard, _partial_name_match
    from core.domain.matching import (
        _token_sort_ratio,
        _bigram_jaccard,
        _partial_name_match,
    )

    assert _token_sort_ratio("", "тест") == 0.0
    assert _token_sort_ratio("тест", "тест") == 1.0
    assert _bigram_jaccard("", "тест") == 0.0
    assert _bigram_jaccard("тест", "тест") == 1.0
    assert _bigram_jaccard("а", "б") == 0.0
    # Substantive token subset partial match (not substring)
    assert _partial_name_match("гамма альфа", "альфа бета гамма") == 0.85

    # 4. Error in alias repository is_alias method
    class BrokenAliasRepo:
        def is_alias(self, a: str, b: str) -> bool:
            raise RuntimeError("DB failure")

    engine_err = MatchingCascadeEngine(alias_resolver=BrokenAliasRepo())  # type: ignore[arg-type]
    cand_a = MatchCandidate(id=1, identifier="Первая Компания", amount=Decimal("100.00"))
    cand_b = MatchCandidate(id=2, identifier="Совершенно Другая", amount=Decimal("100.00"))
    res_err = engine_err.match([cand_a], [cand_b])
    assert res_err.unmapped == 1

    # 5. Reverse alias resolution with callable & callable raising exception
    def reverse_resolver(name: str) -> Sequence[str]:
        if name.lower() == "второй":
            return ["первый"]
        return []

    engine_rev = MatchingCascadeEngine(alias_resolver=reverse_resolver)
    res_rev = engine_rev.match(
        [MatchCandidate(id=1, identifier="первый", amount=Decimal("100.00"))],
        [MatchCandidate(id=2, identifier="второй", amount=Decimal("100.00"))],
    )
    assert res_rev.matched_alias == 1

    def failing_resolver(name: str) -> Sequence[str]:
        raise RuntimeError("Resolver error")

    engine_fail_res = MatchingCascadeEngine(alias_resolver=failing_resolver)
    res_fail_res = engine_fail_res.match(
        [MatchCandidate(id=1, identifier="Первый", amount=Decimal("100.00"))],
        [MatchCandidate(id=2, identifier="Второй", amount=Decimal("100.00"))],
    )
    assert res_fail_res.unmapped == 1

    # 6. Error in record_loss logging handled gracefully & audit_unmapped=False
    def failing_record_loss(**kwargs: object) -> None:
        raise OSError("Disk full")

    engine_log_fail = MatchingCascadeEngine()
    import core.domain.matching as m_mod

    orig_record_loss = m_mod.record_loss
    m_mod.record_loss = failing_record_loss
    try:
        res_fail = engine_log_fail.match(
            [MatchCandidate(id=1, identifier="Ничего", amount=Decimal("100.00"))],
            [],
            options=MatchingOptions(audit_unmapped=True),
        )
        assert res_fail.unmapped == 1
    finally:
        m_mod.record_loss = orig_record_loss

    # audit_unmapped=False branch
    res_no_audit = engine_log_fail.match(
        [MatchCandidate(id=1, identifier="БезАудита", amount=Decimal("100.00"))],
        [],
        options=MatchingOptions(audit_unmapped=False),
    )
    assert res_no_audit.unmapped == 1

    # 7. Already claimed B candidate in Tier 2 and Tier 3
    source_multi_a = [
        MatchCandidate(id=1, identifier="ООО Ромашка", amount=Decimal("100.00")),
        MatchCandidate(id=2, identifier="ООО Ромашка Плюс", amount=Decimal("100.00")),
        MatchCandidate(id=3, identifier="ООО Ромашка Холдинг", amount=Decimal("100.00")),
    ]
    source_single_b = [
        MatchCandidate(id=101, identifier="ООО Ромашка", amount=Decimal("100.00")),
    ]
    multi_res = engine_log_fail.match(source_multi_a, source_single_b)
    assert multi_res.matched_exact == 1
    assert multi_res.unmapped == 2

    # 8. Competing fuzzy candidate where a single candidate in A matches two candidates in B
    cand_single_a = MatchCandidate(
        id=1, identifier="Глобал Трейд Холдинг", amount=Decimal("100.00")
    )
    cands_multi_b = [
        MatchCandidate(id=101, identifier="Глобал Трейд Холдинг Лтд", amount=Decimal("100.00")),
        MatchCandidate(id=102, identifier="Глобал Трейд", amount=Decimal("100.00")),
    ]
    res_competing = engine_log_fail.match([cand_single_a], cands_multi_b)
    assert res_competing.matched_fuzzy == 1
    assert len(res_competing.unmatched_secondary) == 1
