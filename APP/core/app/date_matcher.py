"""Date Parsing and Target Matching Primitives for Ingestion and Consolidation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional


def parse_date_candidates(
    raw_date: Any,
    candidate_years: Optional[List[int]] = None,
) -> List[datetime]:
    if raw_date is None:
        return []

    date_text = str(raw_date).strip()
    if not date_text or date_text == "01.01.1900":
        return []

    for fmt in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            return [datetime.strptime(date_text, fmt)]
        except ValueError:
            continue

    try:
        day_month = datetime.strptime(date_text, "%d.%m")
    except ValueError:
        return []

    years = candidate_years or [datetime.now().year]
    parsed: List[datetime] = []
    seen = set()
    for year in years:
        if year in seen:
            continue
        seen.add(year)
        try:
            parsed.append(day_month.replace(year=year))
        except ValueError:
            continue
    return parsed


def has_explicit_year(raw_date: Any) -> bool:
    if raw_date is None:
        return False

    date_text = str(raw_date).strip()
    if not date_text:
        return False

    for fmt in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            datetime.strptime(date_text, fmt)
            return True
        except ValueError:
            continue
    return False


def date_matches_target(raw_date: Any, target_date: datetime) -> bool:
    if raw_date is None:
        return False

    date_text = str(raw_date).strip()
    if not date_text or date_text == "01.01.1900":
        return False

    if date_text == target_date.strftime("%d.%m.%Y"):
        return True

    if not has_explicit_year(date_text):
        return False

    parsed = parse_date_candidates(date_text, [target_date.year])
    return any(dt.date() == target_date.date() for dt in parsed)


def resolve_row_date_for_filters(
    raw_date: Any,
    target_date: Optional[datetime],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    today: datetime,
    fallback_year: Optional[int] = None,
) -> tuple[Optional[datetime], Optional[str]]:
    date_text = str(raw_date).strip() if raw_date is not None else ""
    if not date_text or date_text == "01.01.1900":
        return None, "invalid_date"

    if not has_explicit_year(date_text) and not fallback_year:
        return None, "missing_year"

    if target_date is not None:
        years = [target_date.year]
    elif start_date is not None and end_date is not None:
        years = list(range(start_date.year, end_date.year + 1))
    else:
        if fallback_year and 1900 <= fallback_year <= 2100:
            years = [fallback_year]
        else:
            years = [today.year]

    candidates = parse_date_candidates(raw_date, years)
    if not candidates:
        return None, "invalid_date"

    if target_date is not None:
        matched = [dt for dt in candidates if dt.date() == target_date.date()]
    elif start_date is not None and end_date is not None:
        matched = [dt for dt in candidates if start_date.date() <= dt.date() <= end_date.date()]
    else:
        matched = candidates

    if not matched:
        return None, "out_of_scope"

    non_future = [dt for dt in matched if dt.date() <= today.date()]
    if not non_future:
        return None, "future_date"

    return min(non_future), None
