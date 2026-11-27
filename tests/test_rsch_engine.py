"""Unit tests for deep RschEngine (Ticket 05)."""

from __future__ import annotations

import threading
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, List

import openpyxl
import pytest

from core.infra.event_queue import (
    OperationCompletedEvent,
    PipelineProgressEvent,
    WorkerEventQueue,
)
from core.infra.excel import ExcelReportWriter
from core.services.rsch_engine import (
    RschEngine,
    RschRequest,
    RschResult,
)


def _create_sample_rsch_file(path: Path, target_date: date) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Выписка"
    headers = [
        "Дата",
        "Контрагент",
        "Клиент",
        "Приход",
        "Расход",
        "Комиссия",
        "Итого",
        "Транзит",
        "Исполнитель",
        "Комментарий",
        "Р/С",
    ]
    ws.append(headers)
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "ООO Ромашка",
            "ООО Ромашка",
            125000.50,
            0,
            1250.00,
            123750.50,
            0,
            "Иванов И.И.",
            "Оплата по счету 101",
            "40702810100000001234",
        ]
    )
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "ИП Сидоров",
            "ИП Сидоров",
            0,
            45000.00,
            450.00,
            -45450.00,
            0,
            "Петров П.П.",
            "Возврат средств",
            "40702810100000005678",
        ]
    )
    # Row with empty contractor/customer -> unmapped
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "",
            "",
            0,
            0,
            0,
            0,
            0,
            "Неизвестный",
            "Непонятная запись",
            "",
        ]
    )
    wb.save(path)
    wb.close()


def test_rsch_request_and_result_immutability() -> None:
    """Verify RschRequest and RschResult are immutable dataclasses."""
    req = RschRequest(target_date="24.08.2026")
    with pytest.raises(FrozenInstanceError):
        req.target_date = "25.08.2026"  # type: ignore[misc]

    res = RschResult(
        success=True,
        output_path=Path("out.xlsx"),
        total_statements=1,
        total_rows=10,
    )
    with pytest.raises(FrozenInstanceError):
        res.total_rows = 20  # type: ignore[misc]


def test_rsch_engine_no_source_files() -> None:
    """Verify RschEngine returns error result if no source files found."""
    engine = RschEngine()
    req = RschRequest(target_date="24.08.2026", source_paths=[])
    res = engine.process_statements(req)

    assert res.success is False
    assert res.output_path is None
    assert res.total_statements == 0
    assert res.total_rows == 0
    assert "не найдены" in (res.error or "")


def test_rsch_engine_cancellation_before_execution(tmp_path: Path) -> None:
    """Verify cooperative cancellation before execution returns early."""
    src = tmp_path / "rsch.xlsx"
    _create_sample_rsch_file(src, date(2026, 8, 24))

    engine = RschEngine()
    cancel_evt = threading.Event()
    cancel_evt.set()

    req = RschRequest(target_date="24.08.2026", source_paths=[src])
    res = engine.process_statements(req, cancel_event=cancel_evt)

    assert res.success is False
    assert res.error == "Операция отменена"


def test_rsch_engine_processes_statements_daily(tmp_path: Path) -> None:
    """Verify daily statement ingestion, decimal parsing, and atomic output."""
    sample_date = date(2026, 8, 24)
    src = tmp_path / "rsch_sample.xlsx"
    _create_sample_rsch_file(src, sample_date)

    out_file = tmp_path / "output" / "RSCH_out.xlsx"
    events: List[Any] = []
    queue = WorkerEventQueue()
    queue.subscribe(lambda ev: events.append(ev))

    writer = ExcelReportWriter()
    engine = RschEngine(excel_writer=writer, event_queue=queue)

    progress_vals: List[float] = []
    file_calls: List[str] = []

    req = RschRequest(
        target_date=sample_date.strftime("%d.%m.%Y"),
        period_mode="day",
        output_path=out_file,
        source_paths=[src],
    )
    res = engine.process_statements(
        req,
        on_progress=lambda p: progress_vals.append(p),
        on_current_file=lambda name, cur, tot: file_calls.append(name),
    )

    assert res.success is True
    assert res.output_path is not None
    assert res.output_path.exists()
    assert res.total_statements == 1
    assert res.total_rows == 3  # 2 valid rows + 1 unmapped row
    assert res.unmapped_rows == 1

    # Verify rows in result
    assert len(res.rows) == 3
    row1 = res.rows[0]
    assert row1["customer"] == "ООО Ромашка"
    assert isinstance(row1["income"], Decimal)
    assert row1["income"] == Decimal("125000.50")
    assert isinstance(row1["commission"], Decimal)
    assert row1["commission"] == Decimal("1250.00")

    # Verify progress events and callbacks
    assert any(isinstance(e, PipelineProgressEvent) for e in events)
    assert any(isinstance(e, OperationCompletedEvent) for e in events)
    assert len(progress_vals) > 0
    assert len(file_calls) > 0

    # Verify openpyxl output structure
    wb = openpyxl.load_workbook(out_file, data_only=True)
    assert "24.08.2026" in wb.sheetnames
    ws = wb["24.08.2026"]
    assert ws.cell(1, 1).value == "Исполнитель"
    assert ws.cell(1, 5).value == "Приход"
    assert ws.cell(1, 6).value == "Расход"
    wb.close()


def test_rsch_engine_period_mode_and_all_mode(tmp_path: Path) -> None:
    """Verify period range mode and all-dates table mode."""
    src1 = tmp_path / "rsch_day1.xlsx"
    src2 = tmp_path / "rsch_day2.xlsx"
    _create_sample_rsch_file(src1, date(2026, 8, 10))
    _create_sample_rsch_file(src2, date(2026, 8, 20))

    engine = RschEngine()

    # 1. Period mode matching range 2026-08-01 to 2026-08-15
    out_period = tmp_path / "rsch_period.xlsx"
    req_period = RschRequest(
        target_date="10.08.2026",
        period_mode="period",
        start_date="01.08.2026",
        end_date="15.08.2026",
        output_path=out_period,
        source_paths=[src1, src2],
    )
    res_period = engine.process_statements(req_period)
    assert res_period.success is True
    # Only src1 rows fall in range
    assert res_period.total_rows == 3

    # 2. All mode matching all available rows
    out_all = tmp_path / "rsch_all.xlsx"
    req_all = RschRequest(
        target_date="all",
        period_mode="all",
        output_path=out_all,
        source_paths=[src1, src2],
    )
    res_all = engine.process_statements(req_all)
    assert res_all.success is True
    assert res_all.total_rows == 6
    wb_all = openpyxl.load_workbook(out_all, data_only=True)
    assert "СВОД" in wb_all.sheetnames
    wb_all.close()
