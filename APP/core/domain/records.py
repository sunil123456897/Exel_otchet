"""Typed immutable domain records for financial entities.

Replaces untyped dictionary clumps across ingestion, curation, and reconciliation
workflows with type-safe, frozen dataclasses.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping, Optional

from core.domain.normalization import parse_decimal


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

        date_val = data.get("date") or data.get("Дата")
        customer_val = (
            data.get("customer")
            or data.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)")
            or data.get("ЗАКАЗЧИК")
        )
        contractor_val = (
            data.get("contractor")
            or data.get("ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)")
            or data.get("ИСПОЛНИТЕЛЬ")
        )
        curator_val = data.get("curator") or data.get("Сотрудник") or data.get("Куратор")

        return cls(
            date=str(date_val) if date_val is not None else None,
            customer=str(customer_val) if customer_val is not None else None,
            contractor=str(contractor_val) if contractor_val is not None else None,
            amount=_dec("amount") if "amount" in data else _dec("сумма", "0.00"),
            income=_dec("income") if "income" in data else _dec("сумма платежа ПРИХОД", "0.00"),
            expense=_dec("expense") if "expense" in data else _dec("сумма платежа РАСХОД", "0.00"),
            commission=_dec("commission") if "commission" in data else _dec("комиссия", "0.00"),
            curator=str(curator_val) if curator_val is not None else None,
            total=_dec("total") if "total" in data else _dec("ИТОГ", "0.00"),
            transit_obligation=_dec("transit_obligation")
            if "transit_obligation" in data
            else _dec("ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ", "0.00"),
            percent_broker=_dec("percent_broker")
            if "percent_broker" in data
            else _dec("% посредника", "0.00"),
            broker1=_dec("broker1") if "broker1" in data else _dec("посредник 1(кэш)", "0.00"),
            broker2=_dec("broker2") if "broker2" in data else _dec("посредник 2", "0.00"),
            percent_broker2=_dec("percent_broker2")
            if "percent_broker2" in data
            else _dec("% посредник 2", "0.00"),
            exchange_rate=_dec("exchange_rate")
            if "exchange_rate" in data
            else _dec("курс", "0.00"),
            currency_amount=_dec("currency_amount")
            if "currency_amount" in data
            else _dec("сумма в валюте", "0.00"),
            currency=str(data.get("currency") or data.get("валюта") or ""),
            filters=str(data.get("filters") or data.get("фильтры") or ""),
            source_file=str(data.get("source_file") or data.get("Источник") or "") or None,
            sheet_name=str(data.get("sheet_name") or data.get("_sheet_name") or "") or None,
            row_index=int(data["row_index"])
            if data.get("row_index") is not None
            else (int(data["_row_index"]) if data.get("_row_index") is not None else None),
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

        date_val = data.get("date") or data.get("Дата")
        account_val = data.get("account") or data.get("Счет")
        customer_val = data.get("customer") or data.get("ЗАКАЗЧИК")
        contractor_val = data.get("contractor") or data.get("Контрагент")
        executor_val = data.get("executor") or data.get("ИСПОЛНИТЕЛЬ")
        desc_val = data.get("description") or data.get("comment") or data.get("Комментарий")

        inc = _dec("income") if "income" in data else _dec("Приход", "0.00")
        exp = _dec("expense") if "expense" in data else _dec("Расход", "0.00")
        amt = _dec("amount") if "amount" in data else (inc if inc != Decimal("0.00") else exp)
        deb = _dec("debit") if "debit" in data else exp
        crd = _dec("credit") if "credit" in data else inc

        return cls(
            date=str(date_val) if date_val is not None else None,
            account=str(account_val) if account_val is not None else None,
            customer=str(customer_val) if customer_val is not None else None,
            amount=amt,
            debit=deb,
            credit=crd,
            description=str(desc_val) if desc_val is not None else None,
            source_file=str(
                data.get("source_file") or data.get("source_path") or data.get("source") or ""
            )
            or None,
            sheet_name=str(data.get("sheet_name") or data.get("source_sheet") or "") or None,
            row_index=int(data["row_index"])
            if data.get("row_index") is not None
            else (int(data["source_row"]) if data.get("source_row") is not None else None),
            contractor=str(contractor_val) if contractor_val is not None else None,
            executor=str(executor_val) if executor_val is not None else None,
            income=inc,
            expense=exp,
            commission=_dec("commission") if "commission" in data else _dec("Комиссия", "0.00"),
            total=_dec("total") if "total" in data else _dec("ИТОГ", "0.00"),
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
