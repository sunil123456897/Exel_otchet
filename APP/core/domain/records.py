"""Typed immutable domain records for financial entities.

Replaces untyped dictionary clumps across ingestion, curation, and reconciliation
workflows with type-safe, frozen dataclasses.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Optional

from core.domain.normalization import parse_decimal


def _parse_record_decimal(
    data: Mapping[str, Any], *keys: str, default: str = "0.00"
) -> Decimal:
    for key in keys:
        if key in data:
            val = data.get(key)
            if val is None or val == "":
                return Decimal(default)
            if isinstance(val, Decimal):
                return val
            try:
                return parse_decimal(val, quantize_cents=True, default_zero=True)
            except Exception:
                return Decimal(default)
    return Decimal(default)


def _first_optional_str(data: Mapping[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        val = data.get(key)
        if val is not None:
            return str(val)
    return None


def _first_optional_int(data: Mapping[str, Any], *keys: str) -> Optional[int]:
    for key in keys:
        val = data.get(key)
        if val is not None:
            return int(val)
    return None


@dataclass(frozen=True)
class ConsolidatedFinancialRecord:
    """Typed immutable domain record for curator consolidated financial rows."""

    date: Optional[str] = None
    customer: Optional[str] = None
    contractor: Optional[str] = None
    amount: Decimal = Decimal("0.00")
    income: Decimal = Decimal("0.00")
    expense: Decimal = Decimal("0.00")
    commission: Decimal = Decimal("0.00")
    curator: Optional[str] = None
    total: Decimal = Decimal("0.00")
    transit_obligation: Decimal = Decimal("0.00")
    percent_broker: Decimal = Decimal("0.00")
    broker1: Decimal = Decimal("0.00")
    broker2: Decimal = Decimal("0.00")
    percent_broker2: Decimal = Decimal("0.00")
    exchange_rate: Decimal = Decimal("0.00")
    currency_amount: Decimal = Decimal("0.00")
    currency: Optional[str] = ""
    filters: Optional[str] = ""
    source_file: Optional[str] = None
    sheet_name: Optional[str] = None
    row_index: Optional[int] = None
    is_template_warning: bool = False
    raw_data: Optional[dict[str, Any]] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ConsolidatedFinancialRecord:
        """Create a ConsolidatedFinancialRecord from a mapping."""
        return cls(
            date=_first_optional_str(data, "date", "Дата"),
            customer=_first_optional_str(
                data, "customer", "ЗАКАЗЧИК (название проекта, наименование ЮЛ)", "ЗАКАЗЧИК"
            ),
            contractor=_first_optional_str(
                data, "contractor", "ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)", "ИСПОЛНИТЕЛЬ"
            ),
            amount=_parse_record_decimal(data, "amount", "сумма"),
            income=_parse_record_decimal(data, "income", "сумма платежа ПРИХОД"),
            expense=_parse_record_decimal(data, "expense", "сумма платежа РАСХОД"),
            commission=_parse_record_decimal(data, "commission", "комиссия"),
            curator=_first_optional_str(data, "curator", "Сотрудник", "Куратор"),
            total=_parse_record_decimal(data, "total", "ИТОГ"),
            transit_obligation=_parse_record_decimal(
                data, "transit_obligation", "ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ"
            ),
            percent_broker=_parse_record_decimal(data, "percent_broker", "% посредника"),
            broker1=_parse_record_decimal(data, "broker1", "посредник 1(кэш)"),
            broker2=_parse_record_decimal(data, "broker2", "посредник 2"),
            percent_broker2=_parse_record_decimal(data, "percent_broker2", "% посредник 2"),
            exchange_rate=_parse_record_decimal(data, "exchange_rate", "курс"),
            currency_amount=_parse_record_decimal(data, "currency_amount", "сумма в валюте"),
            currency=str(data.get("currency") or data.get("валюта") or ""),
            filters=str(data.get("filters") or data.get("фильтры") or ""),
            source_file=str(data.get("source_file") or data.get("Источник") or "") or None,
            sheet_name=str(data.get("sheet_name") or data.get("_sheet_name") or "") or None,
            row_index=_first_optional_int(data, "row_index", "_row_index"),
            is_template_warning=bool(data.get("is_template_warning", False)),
            raw_data=dict(data),
        )


@dataclass(frozen=True)
class RschStatementRecord:
    """Typed immutable domain record for RSCH bank statement rows."""

    date: Optional[str] = None
    account: Optional[str] = None
    customer: Optional[str] = None
    amount: Decimal = Decimal("0.00")
    debit: Decimal = Decimal("0.00")
    credit: Decimal = Decimal("0.00")
    description: Optional[str] = None
    source_file: Optional[str] = None
    sheet_name: Optional[str] = None
    row_index: Optional[int] = None
    contractor: Optional[str] = None
    executor: Optional[str] = None
    income: Decimal = Decimal("0.00")
    expense: Decimal = Decimal("0.00")
    commission: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")
    raw_data: Optional[dict[str, Any]] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RschStatementRecord:
        """Create an RschStatementRecord from a mapping."""
        inc = _parse_record_decimal(data, "income", "Приход")
        exp = _parse_record_decimal(data, "expense", "Расход")
        amt = (
            _parse_record_decimal(data, "amount")
            if "amount" in data
            else (inc if inc != Decimal("0.00") else exp)
        )
        deb = _parse_record_decimal(data, "debit") if "debit" in data else exp
        crd = _parse_record_decimal(data, "credit") if "credit" in data else inc

        return cls(
            date=_first_optional_str(data, "date", "Дата"),
            account=_first_optional_str(data, "account", "Счет"),
            customer=_first_optional_str(data, "customer", "ЗАКАЗЧИК"),
            amount=amt,
            debit=deb,
            credit=crd,
            description=_first_optional_str(data, "description", "comment", "Комментарий"),
            source_file=str(
                data.get("source_file") or data.get("source_path") or data.get("source") or ""
            )
            or None,
            sheet_name=str(data.get("sheet_name") or data.get("source_sheet") or "") or None,
            row_index=_first_optional_int(data, "row_index", "source_row"),
            contractor=_first_optional_str(data, "contractor", "Контрагент"),
            executor=_first_optional_str(data, "executor", "ИСПОЛНИТЕЛЬ"),
            income=inc,
            expense=exp,
            commission=_parse_record_decimal(data, "commission", "Комиссия"),
            total=_parse_record_decimal(data, "total", "ИТОГ"),
            raw_data=dict(data),
        )


@dataclass(frozen=True)
class ReconciliationMatchItem:
    """Typed immutable domain record for reconciliation match results."""

    id: Any
    customer: str
    amount: Decimal
    status: str
    matched_customer: Optional[str] = None
    matched_curator: Optional[str] = None
    score: float = 0.0
    discrepancy_amount: Decimal = Decimal("0.00")
    details: str = ""
    source_file: Optional[str] = None
    row_index: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ReconciliationMatchItem:
        """Create a ReconciliationMatchItem from a mapping."""

        def _dec(key: str, default: str = "0.00") -> Decimal:
            val = data.get(key)
            if val is None or val == "":
                return Decimal(default)
            if isinstance(val, Decimal):
                return val
            try:
                return parse_decimal(val, quantize_cents=True, default_zero=True)
            except Exception:
                return Decimal(default)

        raw_id = data.get("id") if "id" in data else data.get("rsch_id")
        cust = str(data.get("customer") or data.get("rsch_customer") or "")
        amt = _dec("amount") if "amount" in data else _dec("rsch_amount", "0.00")
        stat = str(data.get("status") or "")
        matched_cust = data.get("matched_customer")
        matched_cur = data.get("matched_curator")
        score_val = float(data.get("score", 0.0) or 0.0)
        discrepancy = _dec("discrepancy_amount", "0.00")
        details_val = str(data.get("details") or "")
        source_f = data.get("source_file")
        r_idx = data.get("row_index")

        return cls(
            id=raw_id,
            customer=cust,
            amount=amt,
            status=stat,
            matched_customer=str(matched_cust) if matched_cust is not None else None,
            matched_curator=str(matched_cur) if matched_cur is not None else None,
            score=score_val,
            discrepancy_amount=discrepancy,
            details=details_val,
            source_file=str(source_f) if source_f is not None else None,
            row_index=int(r_idx) if r_idx is not None else None,
        )


__all__ = [
    "ConsolidatedFinancialRecord",
    "RschStatementRecord",
    "ReconciliationMatchItem",
]
