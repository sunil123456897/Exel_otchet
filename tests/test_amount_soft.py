"""Tests for fail-soft amount parsing (Ticket 01)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
import pytest

from core.domain.amount_soft import to_decimal_soft


class TestToDecimalSoft:
    """Test suite for to_decimal_soft fail-soft behavior and loss recording."""

    def test_valid_amounts_parsed_correctly(self) -> None:
        assert to_decimal_soft(
            "1 234,56",
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("1234.56")

        assert to_decimal_soft(
            "5000.00",
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("5000.00")

        assert to_decimal_soft(
            42,
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("42")

        assert to_decimal_soft(
            Decimal("99.99"),
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("99.99")

    def test_empty_none_and_booleans(self) -> None:
        assert to_decimal_soft(
            None,
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("0")

        assert to_decimal_soft(
            "",
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("0")

        assert to_decimal_soft(
            True,
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("1")

        assert to_decimal_soft(
            False,
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("0")

    def test_formula_fallback(self) -> None:
        assert to_decimal_soft(
            "=SUM(A1:A10)",
            error_label="Test",
            source="test.xlsx",
            kind="test_kind",
            reason="test_reason",
        ) == Decimal("0")

    def test_corrupt_data_records_loss_and_returns_zero(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        recorded: list[dict[str, Any]] = []

        def fake_record_loss(**kwargs: Any) -> None:
            recorded.append(kwargs)

        monkeypatch.setattr("core.domain.amount_soft.record_loss", fake_record_loss)

        result = to_decimal_soft(
            "totally_corrupt_amount",
            error_label="Invalid amount",
            source="rsch:bank_statement.xlsx",
            kind="rsch_amount_parse",
            reason="Cell corrupted",
            sheet="Лист1",
            row_index=15,
            field="income",
        )

        assert result == Decimal("0")
        assert len(recorded) == 1
        entry = recorded[0]
        assert entry["source"] == "rsch:bank_statement.xlsx"
        assert entry["kind"] == "rsch_amount_parse"
        assert entry["reason"] == "Cell corrupted"
        assert entry["sheet"] == "Лист1"
        assert entry["row_index"] == 15
        assert entry["field"] == "income"
        assert entry["original_value"] == "totally_corrupt_amount"

    def test_never_raises_on_unhandled_types(self, monkeypatch: pytest.MonkeyPatch) -> None:
        recorded: list[dict[str, Any]] = []
        monkeypatch.setattr("core.domain.amount_soft.record_loss", lambda **kw: recorded.append(kw))

        # Passing an arbitrary unparseable object must fail soft, not crash
        res = to_decimal_soft(
            {"nested": "dictionary"},
            error_label="Type error",
            source="test",
            kind="test",
            reason="dict passed",
        )
        assert res == Decimal("0")
        assert len(recorded) == 1
