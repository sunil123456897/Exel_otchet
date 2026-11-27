"""Tests for 3-Tier Matching Cascade & Data Loss Audit Engine (Ticket 04)."""

from decimal import Decimal
from pathlib import Path

from core.infra.db_connection import SQLiteConnectionManager
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.services.pipelines.reconciliation_pipeline import (
    ReconciliationPipeline,
    ReconciliationMatchStatus,
    ReconciliationResult,
)


def test_3_tier_matching_cascade(tmp_path: Path) -> None:
    """Verify Exact, Alias, and Fuzzy (>=85%) matching tiers and Unmapped categorization."""
    db_path = tmp_path / "cache.db"
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"

    db_manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    db_manager.init_db(schema_path)

    alias_repo = CustomerAliasRepository(db_manager)
    # Add alias: master_customer="ООО Вектор Плюс", rsch_customer="Вектор"
    alias_repo.add_alias("ООО Вектор Плюс", "Вектор")

    pipeline = ReconciliationPipeline(
        alias_repo=alias_repo,
    )

    # Master entries (known canonical entities)
    master_records = [
        {"customer": "ООО Ромашка", "curator": "Иван Иванов", "amount": Decimal("10000.00")},
        {"customer": "ООО Вектор Плюс", "curator": "Иван Иванов", "amount": Decimal("25000.00")},
        {
            "customer": "АО Северный Ветер",
            "curator": "Борис Борисов",
            "amount": Decimal("50000.00"),
        },
    ]

    # RSCH entries to match
    rsch_entries = [
        # Tier 1: Exact match
        {"customer": "ООО Ромашка", "amount": Decimal("10000.00"), "id": 1},
        # Tier 2: Alias match ("Вектор" maps to "ООО Вектор Плюс")
        {"customer": "Вектор", "amount": Decimal("25000.00"), "id": 2},
        # Tier 3: Fuzzy match (>=85% match: "АО Северный Ветер Лтд" vs "АО Северный Ветер")
        {"customer": "АО Северный Ветер Лтд", "amount": Decimal("50000.00"), "id": 3},
        # Below threshold: Unmapped
        {"customer": "Совершенно Незнакомая Компания", "amount": Decimal("99000.00"), "id": 4},
    ]

    result: ReconciliationResult = pipeline.match_entries(master_records, rsch_entries)

    assert result.total_count == 4
    assert result.matched_count == 3
    assert result.unmapped_count == 1

    # Exact match item
    item1 = result.items[0]
    assert item1.status == ReconciliationMatchStatus.EXACT
    assert item1.matched_customer == "ООО Ромашка"

    # Alias match item
    item2 = result.items[1]
    assert item2.status == ReconciliationMatchStatus.ALIAS
    assert item2.matched_customer == "ООО Вектор Плюс"

    # Fuzzy match item
    item3 = result.items[2]
    assert item3.status == ReconciliationMatchStatus.FUZZY
    assert item3.matched_customer == "АО Северный Ветер"
    assert item3.score >= 85

    # Unmapped item
    item4 = result.items[3]
    assert item4.status == ReconciliationMatchStatus.UNMAPPED
    assert item4.matched_customer is None
    assert len(result.audit_entries) >= 1
