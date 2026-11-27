"""Tests for SQL-Backed Paginated Financial Grid (Ticket 06)."""

from decimal import Decimal

from ui.components.paginated_grid import (
    PaginationState,
    paginate_rows,
    filter_financial_rows,
)


def test_pagination_state_calculations() -> None:
    """Verify page count, offset, and slice calculations."""
    state = PaginationState(total_items=125, page_size=50, current_page=1)
    assert state.total_pages == 3
    assert state.has_next is True
    assert state.has_prev is False
    assert state.offset == 0
    assert state.limit == 50

    state.current_page = 3
    assert state.has_next is False
    assert state.has_prev is True
    assert state.offset == 100


def test_paginate_rows_bounds() -> None:
    """Verify in-memory row slicing for current page."""
    rows = [
        {"id": i, "customer": f"Company {i}", "amount": Decimal(f"{i * 10}.00")} for i in range(120)
    ]

    page1 = paginate_rows(rows, page=1, page_size=50)
    assert len(page1) == 50
    assert page1[0]["id"] == 0
    assert page1[-1]["id"] == 49

    page3 = paginate_rows(rows, page=3, page_size=50)
    assert len(page3) == 20
    assert page3[0]["id"] == 100
    assert page3[-1]["id"] == 119


def test_filter_financial_rows() -> None:
    """Verify filter by search text and status filter."""
    rows = [
        {"customer": "ООO Ромашка", "status": "verified", "amount": Decimal("100.00")},
        {"customer": "ИП Иванов", "status": "mismatch", "amount": Decimal("200.00")},
        {"customer": "АО Вектор", "status": "verified", "amount": Decimal("300.00")},
    ]

    # Search filter
    filtered_search = filter_financial_rows(rows, search_query="ромашка")
    assert len(filtered_search) == 1
    assert filtered_search[0]["customer"] == "ООO Ромашка"

    # Status filter
    filtered_status = filter_financial_rows(rows, status_filter="mismatch")
    assert len(filtered_status) == 1
    assert filtered_status[0]["customer"] == "ИП Иванов"
