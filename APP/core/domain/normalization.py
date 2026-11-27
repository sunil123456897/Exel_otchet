"""Canonical normalization engine for financial amounts and text strings.

Provides authoritative parsing of numeric amounts into exact Decimal values
with support for scientific notation, currencies, European comma/dot separators,
negative parenthesized amounts, whitespace, and non-breaking spaces. Also
provides canonical tokenization and entity normalization for Russian business strings.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


class NumericParsingError(ValueError):
    """Raised when a numeric string cannot be parsed and is not a recognized zero pattern."""


RE_NUMERIC_CLEAN = re.compile(r"[^\d.,\-eE+]")
RE_CURRENCY_PRE = re.compile(
    r"(?i)(?:\b(?:usd|eur|rub|rur|gbp|cny|kzt|руб(?:лей|ля)?\.?|коп(?:еек|ейки)?\.?|р\.)\b|[$€£¥₽₸₴₺₩])"
)
RE_CURRENCY_POST = re.compile(
    r"(?i)(?:usd|eur|rub|rur|gbp|cny|kzt|руб(?:лей|ля)?\.?|коп(?:еек|ейки)?\.?|р\.)"
)
RE_SCIENTIFIC = re.compile(r"^[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+$")
TRANS_REMOVE_SPACE = str.maketrans({" ": None, "\xa0": None})

LEGAL_ABBREVIATIONS: dict[str, str] = {
    "ооо": "ооо",
    "ooo": "ооо",
    "зао": "зао",
    "zao": "зао",
    "оао": "оао",
    "oao": "оао",
    "пао": "пао",
    "pao": "пао",
    "ип": "ип",
    "ip": "ип",
    "ао": "ао",
    "ao": "ао",
}

RE_DOTTED_ABBREVIATIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\b[оo]\s*\.\s*[оo]\s*\.\s*[оo]\s*\.?"), " ооо "),
    (re.compile(r"(?i)\b[зz]\s*\.\s*[аa]\s*\.\s*[оo]\s*\.?"), " зао "),
    (re.compile(r"(?i)\b[оo]\s*\.\s*[аa]\s*\.\s*[оo]\s*\.?"), " оао "),
    (re.compile(r"(?i)\b[пp]\s*\.\s*[аa]\s*\.\s*[оo]\s*\.?"), " пао "),
    (re.compile(r"(?i)\b[иi]\s*\.\s*[пp]\s*\.?"), " ип "),
    (re.compile(r"(?i)\b[аa]\s*\.\s*[оo]\s*\.?"), " ао "),
]

RE_PUNCTUATION = re.compile(r"[^\w\s]|_")

_INVALID_KEYWORD_TOKENS: frozenset[str] = frozenset(
    {
        "null",
        "none",
        "#n/a",
        "#ref!",
        "#value!",
        "error",
        "#name?",
        "#num!",
        "#div/0!",
        "н/д",
        "#н/д",
    }
)

_ZERO_KEYWORDS: frozenset[str] = frozenset(
    {
        "nan",
        "-nan",
        "+nan",
        "inf",
        "-inf",
        "+inf",
        "infinity",
        "-infinity",
        "+infinity",
    }
)

_ZERO_DASHES: frozenset[str] = frozenset({"-", "—", "–", "―", "−"})


def _zero_result(*, quantize_cents: bool) -> Decimal:
    return Decimal("0.00") if quantize_cents else Decimal("0")


def _quantize(val: Decimal, *, quantize_cents: bool) -> Decimal:
    if quantize_cents:
        return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return val


def _parse_numeric_primitive(
    val: int | float | Decimal, *, default_zero: bool, quantize_cents: bool
) -> Decimal:
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        if default_zero:
            return _zero_result(quantize_cents=quantize_cents)
        raise NumericParsingError(f"Invalid numeric value: {val}")
    if isinstance(val, Decimal) and (val.is_nan() or val.is_infinite()):
        if default_zero:
            return _zero_result(quantize_cents=quantize_cents)
        raise NumericParsingError(f"Invalid numeric value: {val}")
    return _quantize(Decimal(str(val)), quantize_cents=quantize_cents)


def _is_zero_literal(s_raw: str) -> bool:
    if not s_raw or s_raw in _ZERO_DASHES:
        return True
    return s_raw.lower() in _ZERO_KEYWORDS


def _normalize_separators(s: str) -> str:
    if RE_SCIENTIFIC.match(s):
        return s.replace(",", ".")
    if "," in s and "." in s:
        last_dot = s.rfind(".")
        last_comma = s.rfind(",")
        if last_comma > last_dot:
            return s.replace(".", "").replace(",", ".")
        return s.replace(",", "")
    if "," in s:
        return s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    if s.count(".") > 1:
        parts = s.split(".")
        return "".join(parts[:-1]) + "." + parts[-1]
    return s


def _clean_numeric_string(s_raw: str) -> str:
    s = (
        RE_CURRENCY_PRE.sub("", s_raw)
        .translate(TRANS_REMOVE_SPACE)
        .replace("(", "")
        .replace(")", "")
    )
    return RE_NUMERIC_CLEAN.sub("", RE_CURRENCY_POST.sub("", s))


def _parse_string_decimal(s_raw: str, orig_val: Any, *, quantize_cents: bool, default_zero: bool) -> Decimal:
    if _is_zero_literal(s_raw):
        if default_zero:
            return _zero_result(quantize_cents=quantize_cents)
        raise NumericParsingError(f"Invalid numeric value: {orig_val}")
    if s_raw.lower() in _INVALID_KEYWORD_TOKENS:
        raise NumericParsingError(f"Invalid numeric value: {s_raw}")

    is_negative = "(" in s_raw and ")" in s_raw
    try:
        s = _clean_numeric_string(s_raw)
        if not s or s in _ZERO_DASHES:
            if default_zero and (s in _ZERO_DASHES or not s_raw or any(c.isdigit() for c in s_raw)):
                return _zero_result(quantize_cents=quantize_cents)
            raise NumericParsingError(f"Invalid numeric value: {orig_val}")
        s = s.rstrip(".,")
        if not any(c.isdigit() for c in s):
            raise NumericParsingError(f"Invalid numeric value: {orig_val}")
        res = Decimal(_normalize_separators(s))
        if is_negative:
            res = -abs(res)
        return _quantize(res, quantize_cents=quantize_cents)
    except Exception as exc:
        if isinstance(exc, NumericParsingError):
            raise
        raise NumericParsingError(f"Invalid numeric value: {orig_val}") from exc


def parse_decimal(
    val: Any,
    *,
    quantize_cents: bool = True,
    default_zero: bool = True,
) -> Decimal:
    """Canonical decimal parser for financial amounts."""
    if val is None or val == "" or isinstance(val, bool):
        if default_zero:
            return _zero_result(quantize_cents=quantize_cents)
        raise NumericParsingError(f"Invalid numeric value: {val}")
    if isinstance(val, (int, float, Decimal)):
        return _parse_numeric_primitive(val, default_zero=default_zero, quantize_cents=quantize_cents)
    return _parse_string_decimal(
        str(val).strip(), val, quantize_cents=quantize_cents, default_zero=default_zero
    )


def normalize_token_stream(text: Any) -> list[str]:
    """Canonical token normalizer.

    Lowercases, replaces NBSP with space, normalizes dotted legal entity abbreviations,
    strips punctuation, splits on whitespace, and normalizes legal abbreviations
    ('ооо', 'зао', 'оао', 'пао', 'ип', 'ао').
    """
    if text is None:
        return []

    s = str(text).replace("\xa0", " ").lower()
    for pattern, repl in RE_DOTTED_ABBREVIATIONS:
        s = pattern.sub(repl, s)

    s = RE_PUNCTUATION.sub(" ", s)
    tokens: list[str] = []
    for raw_token in s.split():
        if not raw_token:
            continue
        tok = LEGAL_ABBREVIATIONS.get(raw_token, raw_token)
        tokens.append(tok)
    return tokens


def normalize_canonical_text(text: Any) -> str:
    """Canonical text normalizer returning space-joined normalized tokens."""
    return " ".join(normalize_token_stream(text))


__all__ = [
    "NumericParsingError",
    "parse_decimal",
    "normalize_token_stream",
    "normalize_canonical_text",
]
