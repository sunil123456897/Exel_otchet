"""Unit tests for deep ReconciliationEngine (Ticket 05)."""

from __future__ import annotations

import threading
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, List

import openpyxl
import pytest

from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.db_connection import SQLiteConnectionManager
from core.infra.event_queue import (
    OperationCompletedEvent,
    PipelineProgressEvent,
    WorkerEventQueue,
)
from core.infra.excel import ExcelReportWriter
from core.services.reconciliation_engine import (
    ReconciliationEngine,
    ReconciliationRequest,
    ReconciliationResult,
)


def _create_sample_master_file(path: Path, target_date: date, curator: str = "Иванов И.И.") -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = target_date.strftime("%d.%m.%Y")
    ws.append(["Источник", "ЗАКАЗЧИК", "ИСПОЛНИТЕЛЬ", "Приход", "Расход"])
    ws.append(["Файл1", "ООО Ромашка", curator, 10000.00, 0])
    ws.append(["Файл2", "ООО Вектор Плюс", curator, 25000.00, 0])
    ws.append(["Файл3", "АО Северный Ветер", curator, 50000.00, 0])
    wb.save(path)
    wb.close()


def _create_sample_rsch_recon_file(path: Path, target_date: date) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = target_date.strftime("%d.%m.%Y")
    ws.append(
        ["Дата", "Исполнитель", "Заказчик", "Контрагент", "Комментарий", "Приход", "Расход", "Р/С"]
    )
    # 1. Exact match with ООО Ромашка
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "Иванов",
            "ООО Ромашка",
            "",
            "Оплата 1",
            10000.00,
            0,
            "407028101",
        ]
    )
    # 2. Alias match with ООО Вектор Плюс via "Вектор"
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "Иванов",
            "Вектор",
            "",
            "Оплата 2",
            25000.00,
            0,
            "407028102",
        ]
    )
    # 3. Fuzzy match with АО Северный Ветер via "АО Северный Ветер Лтд"
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "Иванов",
            "АО Северный Ветер Лтд",
            "",
            "Оплата 3",
            50000.00,
            0,
            "407028103",
        ]
    )
    # 4. Unmapped RSCH entry
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "Иванов",
            "Неизвестная фирма",
            "",
            "Оплата 4",
            99000.00,
            0,
            "407028104",
        ]
    )
    wb.save(path)
    wb.close()


def test_reconciliation_request_and_result_immutability() -> None:
    """Verify ReconciliationRequest and ReconciliationResult are immutable dataclasses."""
    req = ReconciliationRequest(tolerance=Decimal("5.00"))
    with pytest.raises(FrozenInstanceError):
        req.tolerance = Decimal("10.00")  # type: ignore[misc]

    res = ReconciliationResult(
        success=True,
        output_path=Path("out.xlsx"),
        matched_count=5,
        discrepancy_count=1,
        unmapped_count=1,
        match_rate=0.8333,
    )
    with pytest.raises(FrozenInstanceError):
        res.matched_count = 10  # type: ignore[misc]


def test_reconciliation_engine_in_memory_cascade(tmp_path: Path) -> None:
    """Verify in-memory 4-tier cascade: exact, alias, fuzzy, and unmapped tiers."""
    db_path = tmp_path / "cache.db"
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"
    db_manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    db_manager.init_db(schema_path)

    alias_repo = CustomerAliasRepository(db_manager)
    alias_repo.add_alias("ООО Вектор Плюс", "Вектор")

    out_file = tmp_path / "recon_in_mem.xlsx"
    engine = ReconciliationEngine(alias_resolver=alias_repo)

    master_records = [
        {"customer": "ООО Ромашка", "curator": "Иванов", "amount": Decimal("10000.00")},
        {"customer": "ООО Вектор Плюс", "curator": "Иванов", "amount": Decimal("25000.00")},
        {"customer": "АО Северный Ветер", "curator": "Иванов", "amount": Decimal("50000.00")},
    ]
    rsch_records = [
        {"customer": "ООО Ромашка", "amount": Decimal("10000.00")},
        {"customer": "Вектор", "amount": Decimal("25000.00")},
        {"customer": "АО Северный Ветер Лтд", "amount": Decimal("50000.00")},
        {"customer": "Неизвестная фирма", "amount": Decimal("99000.00")},
    ]

    req = ReconciliationRequest(
        output_path=out_file,
        master_records=master_records,
        rsch_records=rsch_records,
        tolerance=Decimal("0.00"),
    )
    result = engine.reconcile(req)

    assert result.success is True
    assert result.output_path is not None
    assert result.output_path.exists()
    assert result.matched_count == 3
    # 1 unmatched RSCH record
    assert result.unmapped_count >= 1
    assert result.match_rate == 1.0


def test_reconciliation_engine_tolerance_handling(tmp_path: Path) -> None:
    """Verify tolerance threshold converts minor discrepancies into verified matches."""
    engine = ReconciliationEngine()
    out_file = tmp_path / "recon_tol.xlsx"

    master_records = [
        {"customer": "ООО Ромашка", "amount": Decimal("10000.00")},
        {"customer": "ООО Василек", "amount": Decimal("20000.00")},
    ]
    rsch_records = [
        {"customer": "ООО Ромашка", "amount": Decimal("10005.00")},  # diff 5.00
        {"customer": "ООО Василек", "amount": Decimal("20050.00")},  # diff 50.00
    ]

    # Tolerance = 10.00: Ромашка passes within tolerance (diff 5.00 <= 10.00),
    # Василек (diff 50.00 > 10.00) exceeds tolerance and remains unmapped.
    req = ReconciliationRequest(
        output_path=out_file,
        master_records=master_records,
        rsch_records=rsch_records,
        tolerance=Decimal("10.00"),
    )
    result = engine.reconcile(req)

    assert result.success is True
    assert result.matched_count == 1
    assert result.unmapped_count >= 1
    assert result.discrepancy_count >= 1


def test_reconciliation_engine_cancellation(tmp_path: Path) -> None:
    """Verify cancellation event halts reconciliation promptly."""
    engine = ReconciliationEngine()
    cancel_evt = threading.Event()
    cancel_evt.set()

    req = ReconciliationRequest(
        master_file=tmp_path / "master.xlsx",
        rsch_file=tmp_path / "rsch.xlsx",
    )
    res = engine.reconcile(req, cancel_event=cancel_evt)

    assert res.success is False
    assert res.error == "Операция отменена"


def test_reconciliation_engine_file_based_execution(tmp_path: Path) -> None:
    """Verify end-to-end file reading, cascade matching, and multi-sheet writing."""
    sample_date = date(2026, 8, 24)
    master_p = tmp_path / "master.xlsx"
    rsch_p = tmp_path / "rsch.xlsx"
    out_p = tmp_path / "reconciliation_report.xlsx"

    _create_sample_master_file(master_p, sample_date)
    _create_sample_rsch_recon_file(rsch_p, sample_date)

    events: List[Any] = []
    queue = WorkerEventQueue()
    queue.subscribe(lambda ev: events.append(ev))

    writer = ExcelReportWriter()
    engine = ReconciliationEngine(excel_writer=writer, event_queue=queue)

    req = ReconciliationRequest(
        master_file=master_p,
        rsch_file=rsch_p,
        output_path=out_p,
        curator_code="Общий",
        start_date="24.08.2026",
    )
    result = engine.reconcile(req)

    assert result.success is True
    assert result.output_path is not None
    assert result.output_path.exists()
    assert result.matched_count >= 2

    # Verify event queue publications
    assert any(isinstance(e, PipelineProgressEvent) for e in events)
    assert any(isinstance(e, OperationCompletedEvent) for e in events)

    # Inspect written Excel file
    wb = openpyxl.load_workbook(out_p, data_only=True)
    assert "Общий" in wb.sheetnames
    ws = wb["Общий"]
    assert ws.cell(1, 1).value == "Статус"
    assert ws.cell(1, 3).value == "Заказчик (Мастер)"
    assert ws.cell(1, 5).value == "Сумма (Мастер)"
    assert ws.cell(1, 9).value == "Разница"
    wb.close()
