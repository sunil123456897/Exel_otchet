"""Tests for comprehensive codebase hardening fixes.

Covers:
1. Decimal parsing with thousand separators ("1,234.56", "1 234,56", "1.234,56").
2. IEEE NaN / Inf formula error sanitization in ingestion.
3. CustomerAliasRepository thread safety & transaction rollback.
4. Reconciliation matching with CustomerAliasRepository integration.
5. Preflight file writability checks in RSCH and Reconciliation builders.
"""

from __future__ import annotations

import threading
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import pytest

from core.domain.data_schemas import FinancialRowSchema
from core.domain.utils_helpers import to_decimal, to_decimal_lenient
from core.infra.db_connection import SQLiteConnectionManager
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.reconciliation._collect import (
    MasterReconciliationRow,
    RschReconciliationRow,
    _build_reconciliation_rows,
    _score_pair,
)
from core.infra.reconciliation._utils import STATUS_VERIFIED


# ── 1. Decimal Parsing & Thousand Separator Tests ───────────────────────


def test_financial_row_schema_thousand_separators():
    """Verify comma/space thousand separators are not treated as extra decimal points."""
    row = FinancialRowSchema(
        amount="1,234.56",
        income="1 000 000.50",
        expense="2.500,75",
        total="100.00",
    )
    assert row.amount == Decimal("1234.56")
    assert row.income == Decimal("1000000.50")
    assert row.expense == Decimal("2500.75")
    assert row.total == Decimal("100.00")


def test_to_decimal_helpers_with_various_formats():
    """Verify to_decimal and to_decimal_lenient handle complex string formats."""
    assert to_decimal("1,234.56") == Decimal("1234.56")
    assert to_decimal("1 234 567.89") == Decimal("1234567.89")
    assert to_decimal("1.234,56") == Decimal("1234.56")
    assert to_decimal(True) == Decimal("0.00")
    assert to_decimal(False) == Decimal("0.00")
    assert to_decimal(float("nan")) == Decimal("0.00")
    assert to_decimal(float("inf")) == Decimal("0.00")

    assert to_decimal_lenient("1,234.56") == Decimal("1234.56")
    assert to_decimal_lenient("1.234,56") == Decimal("1234.56")
    assert to_decimal_lenient("1 234 567.89") == Decimal("1234567.89")


# ── 2. IEEE NaN / Inf Sanitization in Ingestion ─────────────────────────


def test_coerce_numeric_cell_nan_inf():
    """Verify _coerce_numeric_cell sanitizes NaN and Inf to 0.00."""
    from core.infra.ingestion_reader import CalamineReader

    reader = CalamineReader(markers={}, aliases={})
    val, has_val, is_warn = reader._coerce_numeric_cell("amount", float("nan"))
    assert val == Decimal("0.00")
    assert not has_val
    assert is_warn

    val, has_val, is_warn = reader._coerce_numeric_cell("amount", float("inf"))
    assert val == Decimal("0.00")
    assert not has_val
    assert is_warn


# ── 3. CustomerAliasRepository Thread Safety & Transactions ─────────────


def test_customer_alias_repository_concurrency_and_transactions(tmp_path: Path):
    """Verify alias repo handles concurrent lookups and CRUD safely."""
    db_file = tmp_path / "test_alias.db"
    conn_mgr = SQLiteConnectionManager(db_file, {"database": {"timeout": 10.0}})
    conn = conn_mgr.get_connection()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS customer_aliases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            master_customer TEXT NOT NULL COLLATE NOCASE,
            rsch_customer   TEXT NOT NULL COLLATE NOCASE,
            notes           TEXT NOT NULL DEFAULT '',
            created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(master_customer, rsch_customer)
        )"""
    )
    conn.commit()
    conn.close()

    repo = CustomerAliasRepository(conn_mgr)

    # Insert initial aliases
    id1 = repo.add_alias("ООО Ромашка", "РОМАШКА ООО", "Тест")
    assert id1 > 0
    assert repo.is_alias("ООО Ромашка", "РОМАШКА ООО")
    assert repo.is_alias("РОМАШКА ООО", "ООО Ромашка")

    # Concurrent reads and writes
    errors = []

    def writer_task():
        try:
            for i in range(10):
                repo.add_alias(f"Клиент {i}", f"CLIENT {i}")
        except Exception as e:
            errors.append(e)

    def reader_task():
        try:
            for _ in range(50):
                repo.is_alias("ООО Ромашка", "РОМАШКА ООО")
        except Exception as e:
            errors.append(e)

    threads = [
        threading.Thread(target=writer_task),
        threading.Thread(target=reader_task),
        threading.Thread(target=reader_task),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert repo.is_alias("Клиент 5", "CLIENT 5")


# ── 4. Reconciliation Matching with Alias Integration ───────────────────


def test_reconciliation_matching_with_alias_repo():
    """Verify reconciliation scoring awards max score when alias repo confirms customer."""

    class MockAliasRepo:
        def is_alias(self, c1: str, c2: str) -> bool:
            pairs = {("альфа трейд", "ооо альфа-трейд")}
            return (c1.lower(), c2.lower()) in pairs or (c2.lower(), c1.lower()) in pairs

    alias_repo = MockAliasRepo()

    mrow = MasterReconciliationRow(
        values=[],
        source="",
        source_link=None,
        customer="Альфа Трейд",
        executor="Иванов И.И.",
        income=Decimal("50000.00"),
        expense=Decimal("0.00"),
        row_index=10,
    )
    rrow = RschReconciliationRow(
        row_id="R1",
        executor="Иванов И.И.",
        customer="ООО Альфа-Трейд",
        contractor="",
        comment="",
        income=Decimal("50000.00"),
        expense=Decimal("0.00"),
        source_link=None,
        row_index=20,
    )

    # Score with alias repo
    score_with_alias = _score_pair(mrow, rrow, alias_repo=alias_repo)
    # Score without alias repo
    score_without_alias = _score_pair(mrow, rrow, alias_repo=None)

    assert score_with_alias >= 100.0  # 50 (executor) + 50 (alias match)
    assert score_with_alias > score_without_alias

    # Build reconciliation rows
    rows = _build_reconciliation_rows([mrow], [rrow], alias_repo=alias_repo)
    assert len(rows) == 1
    assert rows[0].status == STATUS_VERIFIED


# ── 5. Preflight File Writability Checks ─────────────────────────────────


def test_preflight_is_file_writable_in_rsch_and_reconciliation(tmp_path: Path):
    """Verify build_rsch_report and build_reconciliation_report raise PermissionError if target is locked."""
    from core.infra.rsch._build import build_rsch_report
    from core.infra.reconciliation._build import build_reconciliation_report

    out_file = tmp_path / "locked_report.xlsx"

    with (
        patch("core.infra.rsch._build.is_file_writable", return_value=False),
        patch("core.infra.reconciliation._build.is_file_writable", return_value=False),
    ):
        with pytest.raises(PermissionError, match="открыт в другой программе"):
            build_rsch_report([], out_file)

        with pytest.raises(PermissionError, match="открыт в другой программе"):
            build_reconciliation_report(tmp_path / "master.xlsx", tmp_path / "rsch.xlsx", out_file)
