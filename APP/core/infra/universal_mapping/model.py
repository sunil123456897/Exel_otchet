"""Модель данных универсальной сверки: строки, совпадения, результат.

Перенесено из core.infra.universal_mapper (декомпозиция этапа 2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional



__all__ = [
    "UniversalComparisonResult",
    "UniversalRow",
    "ReconciliationMatch",
    "clean_str",
    "_normalize_token",
    "_string_similarity",
]


def clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()

@dataclass
class UniversalRow:
    raw_index: int
    id_val: str = ""
    name_val: str = ""
    amount_val: Decimal = Decimal("0.00")
    date_val: str = ""
    extra_data: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ReconciliationMatch:
    status: str  # "EXACT", "FUZZY_NAME", "AMOUNT_DIFF", "ONLY_IN_A", "ONLY_IN_B"
    score: float
    row_a: Optional[UniversalRow] = None
    row_b: Optional[UniversalRow] = None
    delta_amount: Decimal = Decimal("0.00")
    comment: str = ""

@dataclass
class UniversalComparisonResult:
    file_a_name: str
    file_b_name: str
    total_rows_a: int
    total_rows_b: int
    total_amount_a: Decimal
    total_amount_b: Decimal
    matched_exact_count: int = 0
    matched_fuzzy_count: int = 0
    amount_diff_count: int = 0
    only_in_a_count: int = 0
    only_in_b_count: int = 0
    matches: List[ReconciliationMatch] = field(default_factory=list)

    @property
    def total_matched(self) -> int:
        return self.matched_exact_count + self.matched_fuzzy_count

    @property
    def total_discrepancies(self) -> int:
        return self.amount_diff_count + self.only_in_a_count + self.only_in_b_count

    @property
    def match_rate_percent(self) -> float:
        total = self.total_matched + self.total_discrepancies
        return round((self.total_matched / total * 100.0), 1) if total > 0 else 0.0

def _normalize_token(text: str) -> str:
    """Normalize text by removing legal prefixes, accents, punctuation, and extra spaces."""
    if not text:
        return ""
    t = str(text).replace("\xa0", " ").lower().replace("ё", "е")
    t = re.sub(r'["\'«»()_.,\-/\\#№]', " ", t)
    tokens = [
        w
        for w in t.split()
        if w not in ("ооо", "ип", "зао", "пао", "ао", "нао", "ooo", "llc", "ltd") and len(w) > 1
    ]
    return "".join(tokens)

def _string_similarity(s1: str, s2: str) -> float:
    """Compute string similarity using bigram Jaccard and length-guarded substring checks."""
    t1, t2 = _normalize_token(s1), _normalize_token(s2)
    if not t1 or not t2:
        return 0.0
    if t1 == t2:
        return 1.0
    if len(t1) >= 4 and len(t2) >= 4 and (t1 in t2 or t2 in t1):
        return 0.85
    if len(t1) < 2 or len(t2) < 2:
        return 0.0
    # Jaccard bigram similarity
    b1 = {t1[i : i + 2] for i in range(len(t1) - 1)}
    b2 = {t2[i : i + 2] for i in range(len(t2) - 1)}
    if not b1 or not b2:
        return 0.0
    return len(b1 & b2) / len(b1 | b2)
