from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.domain.records import (
    ConsolidatedFinancialRecord as ConsolidatedFinancialRecord,
    RschStatementRecord as RschStatementRecord,
    ReconciliationMatchItem as ReconciliationMatchItem,
)


class FinancialRowSchema(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True, extra="allow")

    date: Optional[str] = None
    customer: Optional[str] = Field(None, alias="customer")
    contractor: Optional[str] = Field(None, alias="contractor")
    amount: Decimal = Decimal("0.00")
    income: Decimal = Decimal("0.00")
    expense: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")
    transit_obligation: Decimal = Decimal("0.00")
    commission: Decimal = Decimal("0.00")
    percent_broker: Any = Decimal("0.00")
    broker1: Decimal = Decimal("0.00")
    broker2: Decimal = Decimal("0.00")
    percent_broker2: Any = Decimal("0.00")
    exchange_rate: Decimal = Decimal("0.00")
    currency_amount: Decimal = Decimal("0.00")
    currency: Optional[str] = ""
    filters: Optional[str] = ""

    _sheet_name: Optional[str] = None
    _row_index: Optional[int] = None
    _file_path: Optional[str] = None
    is_template_warning: bool = False

    @field_validator("date", mode="before")
    @classmethod
    def validate_date(cls, v: object) -> Optional[str]:
        if v is None:
            return None
        try:
            datetime.strptime(str(v), "%d.%m.%Y")
            return str(v)
        except ValueError:
            # If it's not in DD.MM.YYYY, we don't fail, but we might want to log it.
            # For now, let's just return it as is if it's a string, or None if it's invalid.
            return str(v)

    @field_validator(
        "amount",
        "income",
        "expense",
        "total",
        "transit_obligation",
        "commission",
        "percent_broker",
        "broker1",
        "broker2",
        "percent_broker2",
        "exchange_rate",
        "currency_amount",
        mode="before",
    )
    @classmethod
    def to_decimal(cls, v: object) -> Decimal:
        if v is None or v == "":
            return Decimal("0.00")
        if isinstance(v, bool):
            return Decimal("0.00")
        if isinstance(v, Decimal):
            return v
        if isinstance(v, (int, float)):
            if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                return Decimal("0.00")
            return Decimal(str(v))
        try:
            from core.domain.normalization import parse_decimal

            return parse_decimal(v, quantize_cents=True, default_zero=True)
        except Exception:
            return Decimal("0.00")
