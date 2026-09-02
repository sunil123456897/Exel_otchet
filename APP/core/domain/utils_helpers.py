"""Utility helpers for numeric parsing and text normalization.

Divergent functions in this module route to the canonical normalization engine
in `core.domain.normalization`.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from core.domain.normalization import (
    NumericParsingError as NumericParsingError,
    normalize_canonical_text as normalize_canonical_text,
    normalize_token_stream as normalize_token_stream,
    parse_decimal as parse_decimal,
)

RE_NUMERIC_CLEAN = re.compile(r"[^\d., \-eEP]")
RE_NUMERIC_PERCENT_CLEAN = re.compile(r"[^\d.,\-]")
TRANS_REMOVE_SPACE = str.maketrans({" ": None, "\xa0": None})


def to_decimal(val: Any) -> Decimal:
    """Convert value to Decimal quantized to 2 decimal places.

    Delegates to canonical :func:`core.domain.normalization.parse_decimal`.
    """
    if (
        val is None
        or val == ""
        or (isinstance(val, float) and (math.isnan(val) or math.isinf(val)))
        or isinstance(val, bool)
    ):
        return Decimal("0.00")

    if isinstance(val, str):
        s_raw = val.strip()
        if s_raw.lower() in (
            "nan",
            "null",
            "none",
            "#n/a",
            "#ref!",
            "#value!",
            "error",
            "inf",
            "-inf",
        ):
            raise NumericParsingError(f"Invalid numeric value: {s_raw}")

    return parse_decimal(val, quantize_cents=True, default_zero=True)


def to_decimal_percent(val: Any) -> Any:
    """Percent amount parser.

    Delegates to canonical :func:`core.domain.normalization.parse_decimal`.
    """
    if (
        val is None
        or val == ""
        or (isinstance(val, float) and (math.isnan(val) or math.isinf(val)))
    ):
        return Decimal("0")
    if isinstance(val, bool):
        return Decimal("0")
    if isinstance(val, (int, float, Decimal)):
        return Decimal(str(val))
    try:
        raw = str(val)
        s = raw.translate(TRANS_REMOVE_SPACE)
        if not all(c in "0123456789.,-" for c in s):
            s = RE_NUMERIC_PERCENT_CLEAN.sub("", s)
        if not s:
            return Decimal("0")
        res = parse_decimal(s, quantize_cents=False, default_zero=True)
        if "%" in raw and res > 1:
            res = res / Decimal("100")
        return res
    except (NumericParsingError, ValueError, TypeError, ArithmeticError):
        return Decimal("0")


def normalize_text(value: Any) -> str:
    """Legacy text normalizer preserving existing signature and behavior."""
    if value is None:
        return ""
    return " ".join(str(value).replace("\xa0", " ").lower().split())


def to_decimal_lenient(
    value: Any, *, error_label: str = "Некорректное числовое значение"
) -> Decimal:
    """Lenient amount parser shared by the RSCh and reconciliation pipelines.

    Delegates to canonical :func:`core.domain.normalization.parse_decimal`.
    """
    if value is None or value == "":
        return Decimal("0")
    if isinstance(value, bool):
        return Decimal("1") if value else Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return Decimal("0")
        return Decimal(str(value))
    text = str(value).strip().replace(" ", "").replace("\xa0", "")
    if not text or text.startswith("="):
        return Decimal("0")
    try:
        return parse_decimal(value, quantize_cents=False, default_zero=False)
    except (NumericParsingError, InvalidOperation, ValueError):
        raise ValueError(f"{error_label}: {value}") from None


__all__ = [
    "NumericParsingError",
    "parse_decimal",
    "normalize_token_stream",
    "normalize_canonical_text",
    "to_decimal",
    "to_decimal_percent",
    "normalize_text",
    "to_decimal_lenient",
]
