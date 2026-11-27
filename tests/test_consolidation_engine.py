"""Unit tests for deep ConsolidationEngine (Ticket 04)."""

from __future__ import annotations

import dataclasses
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.infra.event_queue import PipelineProgressEvent, WorkerEventQueue
from core.infra.excel import ExcelReportWriter
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationRequest,
    ConsolidationResult,
)


def test_consolidation_request_and_result_immutability(tmp_path: Path) -> None:
    req = ConsolidationRequest(
        target_date="24.08.2026",
        curator="boris",
        period_mode="day",
        output_path=tmp_path / "out.xlsx",
        employee_map={"Иванов": ["file1.xlsx"]},
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        req.target_date = "25.08.2026"  # type: ignore[misc]

    res = ConsolidationResult(
        success=True,
        output_path=tmp_path / "out.xlsx",
        total_rows=10,
        unmapped_rows=0,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        res.total_rows = 20  # type: ignore[misc]

    assert res.execution_time_seconds == 0.0
    assert res.error is None


def test_consolidation_engine_init_defaults() -> None:
    engine = ConsolidationEngine()
    assert engine.persistence is None
    assert engine.discovery is None
    assert engine.logic_service is None
    assert engine.excel_writer is None
    assert engine.event_queue is None


def test_consolidate_cancellation_before_start() -> None:
    engine = ConsolidationEngine()
    cancel_ev = threading.Event()
    cancel_ev.set()

    req = ConsolidationRequest(target_date="24.08.2026")
    res = engine.consolidate(req, cancel_event=cancel_ev)

    assert res.success is False
    assert res.total_rows == 0
    assert "отменена" in str(res.error).lower()


def test_consolidate_invalid_date() -> None:
    engine = ConsolidationEngine()
    req = ConsolidationRequest(target_date="invalid_date_format")
    res = engine.consolidate(req)

    assert res.success is False
    assert res.total_rows == 0
    assert res.error is not None


def test_consolidate_no_files_found() -> None:
    engine = ConsolidationEngine()
    req = ConsolidationRequest(target_date="24.08.2026")
    res = engine.consolidate(req)

    assert res.success is False
    assert res.total_rows == 0
    assert "не найдены" in str(res.error).lower()


def test_consolidate_locked_output_file(tmp_path: Path) -> None:
    out_file = tmp_path / "locked_output.xlsx"
    out_file.write_text("locked")

    engine = ConsolidationEngine()
    req = ConsolidationRequest(
        target_date="24.08.2026",
        output_path=out_file,
        employee_map={"Иванов": ["file1.xlsx"]},
    )

    with patch("core.services.consolidation_engine.is_file_writable", return_value=False):
        res = engine.consolidate(req)

    assert res.success is False
    assert "занят в excel" in str(res.error).lower()


def test_consolidate_successful_run(tmp_path: Path) -> None:
    out_file = tmp_path / "Master_Output.xlsx"
    ev_queue = WorkerEventQueue()
    received_events = []
    ev_queue.subscribe(received_events.append)

    mock_persistence = MagicMock()
    mock_persistence.get_template_errors.return_value = []

    mock_logic = MagicMock()
    sample_rows = [
        {
            "Дата": "24.08.2026",
            "Источник": "Иванов",
            "Сотрудник": "Иванов",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "ООО Заказчик",
            "ИСПОЛНИТЕЛЬ (наименование ЮЛ, банк)": "ИП Исполнитель",
            "сумма платежа ПРИХОД": 50000.0,
            "сумма платежа РАСХОД": 0.0,
            "комиссия": 1000.0,
            "ИТОГ": 49000.0,
            "% посредника": 2.0,
            "посредник 1(кэш)": 500.0,
            "посредник 2": 0.0,
            "фильтры": "",
        }
    ]
    mock_logic.consolidate.return_value = sample_rows

    excel_writer = ExcelReportWriter()

    engine = ConsolidationEngine(
        persistence=mock_persistence,
        logic_service=mock_logic,
        excel_writer=excel_writer,
        event_queue=ev_queue,
    )

    req = ConsolidationRequest(
        target_date="24.08.2026",
        output_path=out_file,
        employee_map={"Иванов": ["test_file.xlsx"]},
    )

    res = engine.consolidate(req)

    assert res.success is True
    assert res.output_path == out_file
    assert res.output_path.exists()
    assert res.total_rows == 1
    assert res.unmapped_rows == 0
    assert res.error is None
    assert res.execution_time_seconds >= 0.0

    progress_events = [e for e in received_events if isinstance(e, PipelineProgressEvent)]
    assert len(progress_events) >= 3


def test_consolidate_unmapped_rows_tracked_and_audited(tmp_path: Path) -> None:
    out_file = tmp_path / "Unmapped_Output.xlsx"
    mock_persistence = MagicMock()
    mock_persistence.get_template_errors.return_value = [
        {"path": "bad.xlsx", "error": "Template invalid", "error_type": "missing_col"}
    ]

    mock_logic = MagicMock()
    # Row without customer / company
    rows_with_unmapped = [
        {
            "Дата": "24.08.2026",
            "Источник": "Петров",
            "Сотрудник": "Петров",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "Не указано",
            "сумма платежа ПРИХОД": 10000.0,
            "сумма платежа РАСХОД": 0.0,
            "комиссия": 0.0,
            "ИТОГ": 10000.0,
        }
    ]
    mock_logic.consolidate.return_value = rows_with_unmapped

    engine = ConsolidationEngine(
        persistence=mock_persistence,
        logic_service=mock_logic,
        excel_writer=ExcelReportWriter(),
    )

    req = ConsolidationRequest(
        target_date="24.08.2026",
        output_path=out_file,
        employee_map={"Петров": ["file.xlsx"]},
    )

    with patch("core.services.consolidation_engine.record_loss") as mock_record_loss:
        res = engine.consolidate(req)

    assert res.success is True
    assert res.total_rows == 1
    # 1 unmapped row + 1 template error = 2 unmapped
    assert res.unmapped_rows == 2
    assert mock_record_loss.call_count >= 2


def test_consolidate_monthly_and_all_dates_mode(tmp_path: Path) -> None:
    mock_persistence = MagicMock()
    mock_persistence.get_template_errors.return_value = []
    mock_logic = MagicMock()
    mock_logic.consolidate.return_value = [
        {
            "Дата": "15.08.2026",
            "Сотрудник": "Иванов",
            "ЗАКАЗЧИК (название проекта, наименование ЮЛ)": "Клиент",
            "сумма платежа ПРИХОД": 20000.0,
            "ИТОГ": 20000.0,
        }
    ]

    engine = ConsolidationEngine(
        persistence=mock_persistence,
        logic_service=mock_logic,
        excel_writer=ExcelReportWriter(),
    )

    # Monthly mode
    req_month = ConsolidationRequest(
        target_date="01.08.2026",
        period_mode="month",
        start_date="01.08.2026",
        end_date="31.08.2026",
        output_path=tmp_path / "month.xlsx",
        employee_map={"Иванов": ["file.xlsx"]},
    )
    res_month = engine.consolidate(req_month)
    assert res_month.success is True
    assert res_month.output_path is not None and res_month.output_path.exists()

    # All dates mode
    req_all = ConsolidationRequest(
        target_date="all",
        period_mode="all_dates",
        output_path=tmp_path / "all.xlsx",
        employee_map={"Иванов": ["file.xlsx"]},
    )
    res_all = engine.consolidate(req_all)
    assert res_all.success is True
    assert res_all.output_path is not None and res_all.output_path.exists()


def test_consolidate_empty_consolidated_data_fails(tmp_path: Path) -> None:
    mock_persistence = MagicMock()
    mock_logic = MagicMock()
    mock_logic.consolidate.return_value = []

    engine = ConsolidationEngine(
        persistence=mock_persistence,
        logic_service=mock_logic,
        excel_writer=ExcelReportWriter(),
    )

    req = ConsolidationRequest(
        target_date="24.08.2026",
        output_path=tmp_path / "empty.xlsx",
        employee_map={"Иванов": ["file.xlsx"]},
    )

    res = engine.consolidate(req)
    assert res.success is False
    assert "нет данных" in str(res.error).lower()
