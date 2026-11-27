"""Reconciliation pipeline and cascade adapter integration tests."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
from openpyxl import Workbook

from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.db_connection import SQLiteConnectionManager
from core.infra.reconciliation import (
    MasterReconciliationRow,
    RschReconciliationRow,
    build_reconciliation_report,
    master_rows_to_candidates,
    reconcile_rows_via_cascade,
    rsch_rows_to_candidates,
)
from core.services.pipelines.reconciliation_pipeline import (
    ReconciliationMatchStatus,
    ReconciliationPipeline,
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


def test_reconcile_rows_via_cascade_adapter() -> None:
    """Verify master and rsch rows converted to candidates and reconciled via cascade engine."""
    master_rows = [
        MasterReconciliationRow(
            values=["src1", "ООО Ромашка", "Иванов", 10000.00, 0],
            source="src1",
            source_link=None,
            customer="ООО Ромашка",
            executor="Иванов",
            income=Decimal("10000.00"),
            expense=Decimal("0.00"),
            row_index=2,
        ),
        MasterReconciliationRow(
            values=["src2", "ЗАО Вектор", "Петров", 5000.00, 0],
            source="src2",
            source_link=None,
            customer="ЗАО Вектор",
            executor="Петров",
            income=Decimal("5000.00"),
            expense=Decimal("0.00"),
            row_index=3,
        ),
    ]

    rsch_rows = [
        RschReconciliationRow(
            row_id="rsch_1",
            executor="Иванов",
            customer="ООО Ромашка",
            contractor="contr1",
            comment="",
            income=Decimal("10000.00"),
            expense=Decimal("0.00"),
            source_link=None,
            row_index=2,
        ),
        RschReconciliationRow(
            row_id="rsch_2",
            executor="Петров",
            customer="ЗАО Вектор Плюс",
            contractor="contr2",
            comment="",
            income=Decimal("5000.00"),
            expense=Decimal("0.00"),
            source_link=None,
            row_index=3,
        ),
    ]

    candidates_master = master_rows_to_candidates(master_rows)
    candidates_rsch = rsch_rows_to_candidates(rsch_rows)

    assert len(candidates_master) == 2
    assert len(candidates_rsch) == 2
    assert candidates_master[0].amount == Decimal("10000.00")
    assert candidates_master[0].identifier == "ООО Ромашка"

    summary = reconcile_rows_via_cascade(master_rows, rsch_rows)
    assert summary.total_primary == 2
    assert summary.matched_exact == 1
    assert summary.matched_fuzzy == 1
    assert summary.match_rate == 1.0


def test_build_reconciliation_report_smoke() -> None:
    """Smoke test ensuring standard report generation works end-to-end."""
    with tempfile.TemporaryDirectory() as tmpdir:
        master_path = Path(tmpdir) / "master.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "10.06.2026"
        ws.append(["Источник", "ЗАКАЗЧИК", "ИСПОЛНИТЕЛЬ", "Приход", "Расход"])
        ws.append(["user1", "cust1", "exec1", 100, 0])
        wb.save(master_path)
        wb.close()

        rsch_path = Path(tmpdir) / "rsch.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "10.06.2026"
        ws.append(
            ["Источник", "ИСПОЛНИТЕЛЬ", "ЗАКАЗЧИК", "Контрагент", "Комментарий", "Приход", "Расход"]
        )
        ws.append(["src1", "exec1", "cust1", "contr1", "", 100, 0])
        wb.save(rsch_path)
        wb.close()

        output_path = Path(tmpdir) / "recon.xlsx"
        row_count = build_reconciliation_report(
            master_path,
            rsch_path,
            output_path,
            target_date=date(2026, 6, 10),
            drive_letters=(),
        )

        assert row_count > 0
        assert output_path.exists()
