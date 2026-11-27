"""Tests for canonical normalization and utility helpers (Ticket 01)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal
import pytest

from core.domain.normalization import (
    NumericParsingError,
    normalize_canonical_text,
    normalize_token_stream,
    parse_decimal,
)
from core.domain.records import (
    ConsolidatedFinancialRecord,
    ReconciliationMatchItem,
    RschStatementRecord,
)
from core.domain.utils_helpers import (
    normalize_text,
    to_decimal,
    to_decimal_lenient,
    to_decimal_percent,
)


class TestParseDecimal:
    """Comprehensive test suite for canonical parse_decimal."""

    def test_clean_integers_and_floats(self) -> None:
        assert parse_decimal(100) == Decimal("100.00")
        assert parse_decimal(100, quantize_cents=False) == Decimal("100")
        assert parse_decimal(12.3456) == Decimal("12.35")
        assert parse_decimal(12.3456, quantize_cents=False) == Decimal("12.3456")
        assert parse_decimal(Decimal("42.5")) == Decimal("42.50")
        assert parse_decimal(Decimal("42.5"), quantize_cents=False) == Decimal("42.5")

    def test_default_zero_behavior(self) -> None:
        assert parse_decimal(None) == Decimal("0.00")
        assert parse_decimal("", quantize_cents=True) == Decimal("0.00")
        assert parse_decimal("   ", quantize_cents=False) == Decimal("0")
        assert parse_decimal("-") == Decimal("0.00")
        assert parse_decimal("—") == Decimal("0.00")
        assert parse_decimal("–") == Decimal("0.00")
        assert parse_decimal(float("nan")) == Decimal("0.00")
        assert parse_decimal(float("inf")) == Decimal("0.00")
        assert parse_decimal(float("-inf")) == Decimal("0.00")
        assert parse_decimal(Decimal("NaN")) == Decimal("0.00")
        assert parse_decimal(Decimal("Infinity")) == Decimal("0.00")
        assert parse_decimal("nan") == Decimal("0.00")
        assert parse_decimal("inf") == Decimal("0.00")
        assert parse_decimal("-inf") == Decimal("0.00")
        assert parse_decimal(False) == Decimal("0.00")
        assert parse_decimal(True) == Decimal("0.00")

    def test_default_zero_false_raises(self) -> None:
        with pytest.raises(NumericParsingError):
            parse_decimal(None, default_zero=False)
        with pytest.raises(NumericParsingError):
            parse_decimal("", default_zero=False)
        with pytest.raises(NumericParsingError):
            parse_decimal("-", default_zero=False)
        with pytest.raises(NumericParsingError):
            parse_decimal(float("nan"), default_zero=False)
        with pytest.raises(NumericParsingError):
            parse_decimal("nan", default_zero=False)
        with pytest.raises(NumericParsingError):
            parse_decimal(True, default_zero=False)

    def test_european_and_us_formatting(self) -> None:
        assert parse_decimal("1 234,56") == Decimal("1234.56")
        assert parse_decimal("1.234,56") == Decimal("1234.56")
        assert parse_decimal("1,234.56") == Decimal("1234.56")
        assert parse_decimal("1234,56") == Decimal("1234.56")
        assert parse_decimal("1234.56") == Decimal("1234.56")
        assert parse_decimal("1.234.567,89") == Decimal("1234567.89")
        assert parse_decimal("1,234,567.89") == Decimal("1234567.89")
        assert parse_decimal("1\xa0234\xa0567,89") == Decimal("1234567.89")

    def test_currencies(self) -> None:
        assert parse_decimal("$1,234.56") == Decimal("1234.56")
        assert parse_decimal("$ 1 234.56") == Decimal("1234.56")
        assert parse_decimal("€ 1.234,56") == Decimal("1234.56")
        assert parse_decimal("1 234,56 ₽") == Decimal("1234.56")
        assert parse_decimal("1 234.56 руб.") == Decimal("1234.56")
        assert parse_decimal("1 234.56 USD") == Decimal("1234.56")
        assert parse_decimal("1 234,56 EUR") == Decimal("1234.56")

    def test_negative_parentheses_and_signs(self) -> None:
        assert parse_decimal("(1 234,56)") == Decimal("-1234.56")
        assert parse_decimal("(€ 1.234,56)") == Decimal("-1234.56")
        assert parse_decimal("($1,234.56)") == Decimal("-1234.56")
        assert parse_decimal("-1234.56") == Decimal("-1234.56")
        assert parse_decimal("+1234.56") == Decimal("1234.56")

    def test_scientific_notation(self) -> None:
        assert parse_decimal("1.23e+4") == Decimal("12300.00")
        assert parse_decimal("1.23e4") == Decimal("12300.00")
        assert parse_decimal("1.23e-2") == Decimal("0.01")
        assert parse_decimal("1.23e-2", quantize_cents=False) == Decimal("0.0123")
        assert parse_decimal("-2.5e3") == Decimal("-2500.00")

    def test_invalid_strings_raise(self) -> None:
        for invalid in ("#N/A", "#REF!", "#VALUE!", "error", "null", "none", "н/д", "ООО Ромашка"):
            with pytest.raises(NumericParsingError):
                parse_decimal(invalid)


class TestTokenNormalization:
    """Tests for normalize_token_stream and normalize_canonical_text."""

    def test_empty_and_none(self) -> None:
        assert normalize_token_stream(None) == []
        assert normalize_token_stream("") == []
        assert normalize_token_stream("   ") == []
        assert normalize_canonical_text(None) == ""
        assert normalize_canonical_text("") == ""

    def test_case_and_nbsp(self) -> None:
        assert normalize_token_stream("ПРОЕКТ\xa0ТЕСТ") == ["проект", "тест"]
        assert normalize_canonical_text("ПРОЕКТ\xa0ТЕСТ") == "проект тест"

    def test_punctuation_stripping(self) -> None:
        text = "ООО «Ромашка-Плюс», г. Москва (филиал №1)"
        tokens = normalize_token_stream(text)
        assert tokens == ["ооо", "ромашка", "плюс", "г", "москва", "филиал", "1"]
        assert normalize_canonical_text(text) == "ооо ромашка плюс г москва филиал 1"

    def test_legal_abbreviations_cyrillic_and_latin(self) -> None:
        assert normalize_token_stream('ООО "Альфа"') == ["ооо", "альфа"]
        assert normalize_token_stream('OOO "Alpha"') == ["ооо", "alpha"]
        assert normalize_token_stream("ЗАО «Север»") == ["зао", "север"]
        assert normalize_token_stream('ZAO "North"') == ["зао", "north"]
        assert normalize_token_stream("ОАО Восток") == ["оао", "восток"]
        assert normalize_token_stream("OAO East") == ["оао", "east"]
        assert normalize_token_stream("ПАО Сбер") == ["пао", "сбер"]
        assert normalize_token_stream("PAO Bank") == ["пао", "bank"]
        assert normalize_token_stream("ИП Иванов") == ["ип", "иванов"]
        assert normalize_token_stream("IP Ivanov") == ["ип", "ivanov"]
        assert normalize_token_stream("АО Тинькофф") == ["ао", "тинькофф"]
        assert normalize_token_stream("AO Bank") == ["ао", "bank"]

    def test_dotted_abbreviations(self) -> None:
        assert normalize_token_stream("О.О.О. Вектор") == ["ооо", "вектор"]
        assert normalize_token_stream("З.А.О. Север") == ["зао", "север"]
        assert normalize_token_stream("И.П. Иванов И.И.") == ["ип", "иванов", "и", "и"]


class TestLegacyFunctionRouting:
    """Verify that existing functions maintain compatibility."""

    def test_to_decimal(self) -> None:
        assert to_decimal("1 234,56") == Decimal("1234.56")
        assert to_decimal(None) == Decimal("0.00")
        assert to_decimal("") == Decimal("0.00")
        assert to_decimal("-") == Decimal("0.00")
        assert to_decimal(10) == Decimal("10.00")
        assert to_decimal(10.555) == Decimal("10.56")
        with pytest.raises(NumericParsingError):
            to_decimal("#N/A")
        with pytest.raises(NumericParsingError):
            to_decimal("nan")
        with pytest.raises(NumericParsingError):
            to_decimal("error")

    def test_to_decimal_lenient(self) -> None:
        assert to_decimal_lenient(None) == Decimal("0")
        assert to_decimal_lenient("") == Decimal("0")
        assert to_decimal_lenient(True) == Decimal("1")
        assert to_decimal_lenient(False) == Decimal("0")
        assert to_decimal_lenient(123.456) == Decimal("123.456")
        assert to_decimal_lenient("=SUM(A1:A5)") == Decimal("0")
        assert to_decimal_lenient("1 234,56") == Decimal("1234.56")
        with pytest.raises(ValueError, match="Некорректное числовое значение"):
            to_decimal_lenient("corrupt_value")

    def test_to_decimal_percent(self) -> None:
        assert to_decimal_percent(None) == Decimal("0")
        assert to_decimal_percent(False) == Decimal("0")
        assert to_decimal_percent("5%") == Decimal("0.05")
        assert to_decimal_percent("5") == Decimal("5")
        assert to_decimal_percent(0.05) == Decimal("0.05")
        assert to_decimal_percent("invalid") == Decimal("0")

    def test_normalize_text(self) -> None:
        assert normalize_text('  ООО\xa0"Ромашка"  ') == 'ооо "ромашка"'
        assert normalize_text(None) == ""


class TestTypedDomainRecords:
    """Verify typed immutable domain records."""

    def test_consolidated_financial_record_immutability(self) -> None:
        rec = ConsolidatedFinancialRecord(
            date="01.05.2026",
            customer="ООО Тест",
            amount=Decimal("100.00"),
        )
        assert rec.date == "01.05.2026"
        assert rec.customer == "ООО Тест"
        assert rec.amount == Decimal("100.00")
        with pytest.raises(FrozenInstanceError):
            rec.amount = Decimal("200.00")  # type: ignore[misc]

    def test_consolidated_financial_record_from_dict(self) -> None:
        raw = {
            "Дата": "02.05.2026",
            "ЗАКАЗЧИК": "ООО Заказчик",
            "ИСПОЛНИТЕЛЬ": "Альфа",
            "сумма": "1 234,56",
            "сумма платежа ПРИХОД": "1000,00",
            "сумма платежа РАСХОД": "0",
            "комиссия": "2.5%",
            "ИТОГ": "975,00",
            "Куратор": "Иван",
        }
        rec = ConsolidatedFinancialRecord.from_dict(raw)
        assert rec.date == "02.05.2026"
        assert rec.customer == "ООО Заказчик"
        assert rec.contractor == "Альфа"
        assert rec.amount == Decimal("1234.56")
        assert rec.income == Decimal("1000.00")
        assert rec.expense == Decimal("0.00")
        assert rec.commission == Decimal("2.50")
        assert rec.total == Decimal("975.00")
        assert rec.curator == "Иван"

    def test_rsch_statement_record_from_dict(self) -> None:
        raw = {
            "date": "03.05.2026",
            "account": "40702810...",
            "customer": "ООО Клиент",
            "income": "5 000,00",
            "expense": "0",
            "comment": "Оплата по счету",
            "source_path": "statement.xlsx",
            "source_sheet": "РСЧ",
            "source_row": 5,
        }
        rec = RschStatementRecord.from_dict(raw)
        assert rec.date == "03.05.2026"
        assert rec.account == "40702810..."
        assert rec.customer == "ООО Клиент"
        assert rec.income == Decimal("5000.00")
        assert rec.amount == Decimal("5000.00")
        assert rec.credit == Decimal("5000.00")
        assert rec.debit == Decimal("0.00")
        assert rec.description == "Оплата по счету"
        assert rec.source_file == "statement.xlsx"
        assert rec.sheet_name == "РСЧ"
        assert rec.row_index == 5
        with pytest.raises(FrozenInstanceError):
            rec.amount = Decimal("0")  # type: ignore[misc]

    def test_reconciliation_match_item_from_dict(self) -> None:
        raw = {
            "rsch_id": 42,
            "rsch_customer": "ООО Клиент",
            "rsch_amount": "1 500,00",
            "status": "EXACT",
            "matched_customer": "ООО Клиент",
            "matched_curator": "Иван",
            "score": 100.0,
            "discrepancy_amount": "0.00",
            "details": "Exact customer and amount match",
        }
        item = ReconciliationMatchItem.from_dict(raw)
        assert item.id == 42
        assert item.customer == "ООО Клиент"
        assert item.amount == Decimal("1500.00")
        assert item.status == "EXACT"
        assert item.matched_customer == "ООО Клиент"
        assert item.matched_curator == "Иван"
        assert item.score == 100.0
        assert item.discrepancy_amount == Decimal("0.00")
        assert item.details == "Exact customer and amount match"
        with pytest.raises(FrozenInstanceError):
            item.score = 90.0  # type: ignore[misc]
